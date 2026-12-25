#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Mon Nov 13 22:15:15 2023

@author: galizia

This is the log2list file for Jena November 2023, Devasena data
adjusted to Lilith, Zeiss, Konstanz 2026

Data is Zeiss .lsm files, one file for each measurement/stimulus.
All .lsm files for one animal/experiment are in one folder.
Run this program for each animal/folder; within that folder select all
measurements.

This program will create the list file: metadata read from the .lsm files,
plus information parsed from the file names (see parse_label).
Adjust details either in here (for all files), or in the resulting excel
tables.

Where to find things in this file:
    1. SETTINGS          paths, output format, default values of all columns
    2. FILE NAMES        parse_label, parse_concentration, custom_func
    3. FILE PATHS        where the .lsm file sits in the 01_DATA folder
    4. MEASUREMENT FILTER which measurements are not used
    5. MAIN              the steps, from file selection to the list file

Expected file name (odor name = first 4 characters of the 4th element):
    <animal>_<date>_<measu>_<ODOR><conc>_<more>.lsm
    LF_261030_01_ISOE2_d55.lsm  ->  animal LF_261030, measurement 01,
                                    odor ISOE, concentration -2
"""
import logging
import math
import os
import pathlib as pl
from collections import OrderedDict

import pandas as pd
from view.python_core.flags import FlagsManager
from view.python_core.measurement_list import MeasurementList
from view.python_core.measurement_list.importers import get_importer_class

logging.basicConfig(level=logging.INFO)


# ======================================================================
# 1. SETTINGS
# ======================================================================
LE_loadExp = 20

# Mother of all Folders of your dataset
# On Windows, if you copy paths from the file explorer, make sure the string
# below is always of the form r"......"
# STG_MotherOfAllFolders = "/Users/galizia/Documents/DATA/lilith/"  # HD
# STG_MotherOfAllFolders = "/Volumes/AG_Galizia/LilithFilaferro/DATA/CONFOCAL/"  # server
# use dynamic path, if this is in 06_PROGS, then the mother folder is one level up
STG_MotherOfAllFolders = pl.Path(__file__).parent.resolve()

# Folder names in VIEW organization, inside STG_MotherOfAllFolders:
# the "Data" folder containing the data ...
DATA_FOLDER_NAME = "01_DATA"
STG_Datapath = DATA_FOLDER_NAME
# ... and the "Lists" folder containing the list files
STG_OdorInfoPath = "02_LISTS"

# Time zone in which the clock time of the recording (StartTime) is shown.
# 'UTC' in the list file is a Unix time stamp (seconds), which has no time
# zone; this setting decides which clock time it is converted to.
# Use None for the time zone of the computer running this script.
TIMEZONE = "Europe/Berlin"

# Measurement list output extension, e.g. ".lst", ".lst.xls", ".lst.xlsx",
# ".settings.xls"
measurement_output_extension = ".lst.xlsx"

# ----------------------------------------------------------------------
# Names of columns that will be overwritten by old values.
# These will only be used if a measurement list file with the same name as
# the current output file exists.
# ----------------------------------------------------------------------
overwrite_with_old_values = [
    "Line", "PxSzX", "PxSzY", "Age", "Sex", "Prefer",
    "Comment", "Analyze", "Odour", "OConc",
]

# ----------------------------------------------------------------------
# A dictionary containing default values for metadata.
# Only metadata included in this dictionary will be written.
# Note that columns of the output measurement list files will have the same
# order as below. Commented entries: uncomment and specify a default value to
# include more columns (they are left at their position on purpose).
# ----------------------------------------------------------------------
default_values = OrderedDict()

# Measu: unique identifier for each line; 0, 1, 2, ... in the order of the
# recording time (set in collect_metadata)
default_values['Measu'] = 0
# MeasuZ: measurement number from the Zeiss file name (see parse_label)
default_values['MeasuZ'] = 0
default_values['Label'] = "none"
# Odour, OConc: stimulus name and concentration; parsed from the label in
# custom_func below
default_values['Odour'] = 'MyOdorL'
default_values['OConc'] = -2
default_values['Analyze'] = '-1'  # whether to analyze in VIEWoff. Default 1

default_values['Cycle'] = 0  # how many ms per frame, read from .lsm file
default_values['DBB1'] = 'none'  # lsm file name of raw data
default_values['UTC'] = 0  # recording time, extracted from file
# both calculated from UTC in add_time_columns
default_values['StartTime'] = 'none'  # time of day, e.g. 11:38:12
default_values['RelStartTime'] = 'none'  # time since earliest measurement

# um per pixel; -1.0 indicates that this information is not available.
# True value is read from .lsm file
default_values['PxSzX'] = '-1.0'
default_values['PxSzY'] = '-1.0'

# wavelength of stimulus. In TILL, from .log file, In Zeiss LSM, from .lsm file
default_values['Lambda'] = 0

# These will be automatically filled for LE_loadExp=4
# file name of raw data in dual wavelength recordings (FURA)
default_values['dbb2'] = 'none'

# block for first stimulus
# default_values['StimON'] = -1  # onset, unit: frames, count starts at 1
# default_values['StimOFF'] = -1  # offset, unit: frames, count starts at 1
default_values['StimLen'] = 200  # stimulus length in ms (alt. to StimOFF)
default_values['StimONms'] = '2000'  # onset in ms from start (alt. to StimON)

# block for second stimulus
# default_values['Stim2ON'] = 0  # onset, unit: frames, count starts at 1
# default_values['Stim2OFF'] = 0  # offset, unit: frames, count starts at 1
# default_values['Stim2Len'] = 0  # length in ms (alt. to Stim2OFF)
# default_values['Stim2ONms'] = -1  # onset in ms from start (alt. to Stim2ON)

default_values['Age'] = -1
default_values['Sex'] = 'f'  # 'f', 'm', 'u' (unknown)
default_values['Side'] = 'none'
default_values['Comment'] = 'none'

# default_values['MTime'] = 0
# default_values['Control'] = 0
# default_values['Pharma'] = 'none'
# default_values['PhTime'] = 0
# default_values['PhConc'] = 0
# default_values['ShiftX'] = 0
# default_values['ShiftY'] = 0
# default_values['StimISI'] = 0
# default_values['setting'] = 'none'
# default_values['dbb3'] = 'none'
# default_values['PosZ'] = 0
# default_values['Countl'] = 0
# default_values['slvFlip'] = 0


# ======================================================================
# 2. FILE NAMES: information parsed from the label (= .lsm file name)
# ======================================================================
def parse_label(label):
    """
    Split a label like LF_261030_01_ISOE2_d55.lsm into its parts.
    Now: LF_261210d_Cal520_PN_01_ISOE2_d40_PULSES

    :return: dict with
        animal        first two elements, 'LF_261030'
        measu         fifth element, '01'
        odour         first four characters of the sixth element, 'ISOE'
        concentration the rest of the sixth element with a '-' in front,
                      '-2'. Not yet converted to a number, see
                      parse_concentration.
    """
    elements = label.split("_")
    if len(elements) < 4:
        raise ValueError(
            f"Cannot parse the file name '{label}': expected at least four "
            f"elements separated by '_', as in LF_261030_01_ISOE2_d55.lsm"
        )
    odour_and_conc = elements[5] if len(elements) > 5 else elements[4]
    animal = "_".join(elements[:2])
    measu = elements[4]
    odour = odour_and_conc[0:4]
    concentration = "-" + odour_and_conc[4:]
    pulses = False
    if 'pulses' in label.lower():
        logging.info(f"File name '{label}' contains 'pulses'; Use fixed values.")
        pulses = True
    return {
        "animal": animal,
        "measu": measu,
        "odour": odour,
        "concentration": concentration,
        "pulses": pulses
    }



def parse_concentration(text):
    """
    Convert the concentration text to a number, e.g. '-2' -> -2.0.
    Non-finite values (nan, inf) become 0.0.
    NOTE: if the text is not a number (e.g. no concentration in the file
    name, so text is only '-'), this returns the STRING '-0', not the number
    0.0 (the original comment said 0.0). Left as in the original code.
    """
    try:
        value = float(text)
        return value if math.isfinite(value) else 0.0
    except (ValueError, TypeError):
        return '-0'


def custom_func(list_row: pd.Series, animal_tag: str) -> pd.Series:
    """
    Modify the list entries after automatic parsing of metadata.
    This indicates what needs to be done for ONE row; it is applied
    internally to all rows of the measurement list.
    """
    info = parse_label(list_row["Label"])

    list_row["Odour"] = info["odour"]
    list_row["OConc"] = parse_concentration(info["concentration"])
    list_row["Comment"] = os.path.basename(__file__)
    list_row["MeasuZ"] = info["measu"]
    # NOTE: 'Animal' is not in default_values, so it is probably not written
    # to the list file.
    list_row["Animal"] = info["animal"]
    # special treatment if 'pulses' is in animal name
    if info["pulses"]:
        #list_row["Odour"] = 6*info["odour"]
        #list_row["OConc"] = 6*list_row["OConc"]
        list_row["StimONms"] = '60000, 68000, 76000, 84000, 92000, 100000'
        list_row["StimLen"] = 2000
        list_row["Comment"] += "; Pulses: 6 stimuli, 1s each, 5s apart"

    return list_row


# ======================================================================
# 3. FILE PATHS: special treatment for Zeiss and Lilith
# ======================================================================
def get_dbb1_and_animal(raw_data_file):
    """
    The data is in animal/Images/measurement.lsm, and not in
    animal/measurement.lsm, so DBB1 has to include the 'Images' folder.
    e.g. .../01_DATA/LF_261030b_Cal520_PN.mdb/Images/LF_261030_01_ISOE2_d55.lsm

    :return: (dbb1, animal)
        dbb1    file name + two upstream folders:
                'LF_261030b_Cal520_PN.mdb/Images/LF_261030_01_ISOE2_d55.lsm'
        animal  the folder right after 01_DATA, 'LF_261030b_Cal520_PN.mdb'
    """
    parts = pl.PurePath(raw_data_file).parts
    dbb1 = "/".join(parts[-3:])
    animal = parts[parts.index(DATA_FOLDER_NAME) + 1]
    return dbb1, animal


# ======================================================================
# 4. MEASUREMENT FILTER
# ======================================================================
def measurement_filter(s):
    """
    The criteria for excluding measurements.
    Currently applicable only for tillvision setups.
    Excluded are:
        blocks that have "Snapshot" or "Delta" in the name
        blocks with less than two frames or no calibration
    """
    name = s["Label"]
    label_not_okay = name.count('Snapshot') > 0 or name.count('Delta') > 0
    label_okay = not label_not_okay

    atleast_two_frames = False
    if type(s["Timing_ms"]) is str:
        if (
            len(s["Timing_ms"].split(' ')) >= 2
            and s["Timing_ms"] != "(No calibration available)"
        ):
            atleast_two_frames = True

    return label_okay and atleast_two_frames


# ======================================================================
# 5. MAIN
# ======================================================================
def make_flags():
    """FlagsManager object with the folders specified above."""
    flags = FlagsManager()
    flags.update_flags(
        {
            "STG_MotherOfAllFolders": STG_MotherOfAllFolders,
            "STG_OdorInfoPath": os.path.join(
                STG_MotherOfAllFolders, STG_OdorInfoPath
            ),
            "STG_Datapath": os.path.join(
                STG_MotherOfAllFolders, STG_Datapath
            ),
        }
    )
    return flags


def add_time_columns(metadata_df):
    """
    Add two columns, calculated from the column 'UTC' (Unix time, seconds):
        StartTime     time of day of the measurement, e.g. 11:38:12
        RelStartTime  time since the earliest measurement in the table
                      (which is 00:00:00), e.g. 00:02:18. Format is
                      HH:MM:SS; hours can be more than 24.
    Seconds are truncated (as in the Gerstel script), so that RelStartTime is
    exactly the difference of the displayed StartTimes.
    """
    start_time = (
        pd.to_datetime(metadata_df["UTC"], unit="s", utc=True)
        .dt.tz_convert(TIMEZONE)
        .dt.floor("s")
    )
    relative_seconds = (start_time - start_time.min()).dt.total_seconds()

    def _hh_mm_ss(seconds):
        if pd.isna(seconds):  # no UTC available for this measurement
            return "none"
        seconds = int(seconds)
        hours, rest = divmod(seconds, 3600)
        minutes, secs = divmod(rest, 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"

    metadata_df["StartTime"] = start_time.dt.strftime("%H:%M:%S").fillna("none")
    metadata_df["MTime"] = relative_seconds.map(_hh_mm_ss)
    return metadata_df


def collect_metadata(importer, animal_tag_raw_data_mapping):
    """
    Collect the metadata of all single measurements into one table, sorted
    by recording time (UTC) and indexed by 'Measu', which counts the
    measurements 0, 1, 2, ... in that order. Data for one animal is in one
    folder, the user selected all measurements for this animal.
    """
    metadata_list = []
    for measurement_tag, raw_data_files in animal_tag_raw_data_mapping.items():
        print('running measurement_tag: ', measurement_tag)

        # automatically parse metadata
        metadata_one_measurement = importer.import_metadata(
            raw_data_files=raw_data_files,
            measurement_filter=measurement_filter,
        )

        # assuming there is only one file per measurement, which is the case
        # for Zeiss LSM files
        dbb1, animal = get_dbb1_and_animal(raw_data_files[0])
        metadata_one_measurement['DBB1'] = dbb1
        metadata_one_measurement['Animal'] = animal

        metadata_list.append(metadata_one_measurement)

    metadata_df = pd.concat(metadata_list)
    # earliest measurement first (measurements without UTC go to the end);
    # stable, so measurements with equal UTC keep their order of selection
    metadata_df = metadata_df.sort_values('UTC', kind='stable')
    # number the measurements in this (time) order
    metadata_df['Measu'] = range(len(metadata_df))
    metadata_df.set_index('Measu', inplace=True, drop=False)
    # needs all measurements (earliest time), hence only after concat
    metadata_df = add_time_columns(metadata_df)
    return metadata_df


def main():
    flags = make_flags()

    # initialize importer
    importer_class = get_importer_class(LE_loadExp)
    importer = importer_class(default_values)

    # open a dialog for choosing raw data files
    # this returns a dictionary where keys are animal tags (STG_ReportTag)
    # and values are lists of associated raw data files
    animal_tag_raw_data_mapping = importer.ask_for_files(
        default_dir=flags["STG_Datapath"]
    )
    if len(animal_tag_raw_data_mapping) == 0:
        raise IOError("No files were chosen!")

    metadata_df = collect_metadata(importer, animal_tag_raw_data_mapping)

    # inform user if no usable measurements were found
    if metadata_df.shape[0] == 0:
        logging.info(
            "No usable measurements were found among the files chosen. "
            "Not creating a list file"
        )
        return

    animal_tag = metadata_df['Animal'].iloc[0]  # animal tag from first row

    # create a new Measurement list object from parsed metadata
    measurement_list = MeasurementList.create_from_df(
        LE_loadExp=LE_loadExp, df=metadata_df
    )

    # set analyze to 0 if raw data files don't exist
    measurement_list.sanitize(
        flags=flags, data_file_extensions=importer.movie_data_extensions
    )

    # apply custom modifications from custom_func above
    measurement_list.update_from_custom_func(
        custom_func=custom_func, animal_tag=animal_tag
    )

    # construct the name of the output file
    flags.update_flags({"STG_ReportTag": animal_tag})
    out_file = f"{flags.get_lst_file_stem()}{measurement_output_extension}"

    # write measurement file to list
    measurement_list.write_to_list_file(
        lst_fle=out_file,
        columns2write=default_values.keys(),
        overwrite_old_values=overwrite_with_old_values,
    )


if __name__ == "__main__":
    main()
