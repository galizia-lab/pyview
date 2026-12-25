'''
Procedure to export tiff files.
As a 3D big stack, concatenating all signal movies of the measurements of an animal. 
The tiff files are saved in the op dir of each animal, 
with a name that includes the calculation method used 
(e.g. raw, dF/F, etc.). 
Alongside the tiff file, an .lst file is saved that contains the 
measurement list for the animal, but only those measurements 
that have been exported (i.e. those with analyze= 1 or -1, or what selected). 
The .lst file is saved in Excel format and has the same name as the tiff file 
but with .lst.xlsx extension.

'''


import view 
from view.python_core import view_object
from view.python_core.io import write_tif_2Dor3D
from view.python_core.matfile import export_processed_data_as_mat_file
import pathlib as pl
import numpy as np

# this tells view all settings including the folder structure of your project
# On Windows, if you copy paths from the file explorer, make sure the string below is always of the form r"......"
# this tells view all settings including the folder structure of your project
# On Windows, if you copy paths from the file explorer, make sure the string below is always of the form r"......"
moaf = r"/Users/galizia/Documents/DATA/lilith/"

# this tells view all settings including the folder structure of your project
# On Windows, if you copy paths from the file explorer, make sure the string below is always of the form r"......"
ymlfile = moaf + r"lilith_pyView exportTiff.yml"
# any  manual changes to flags, add to dictionary as required
# any  manual changes to flags, add to dictionary as required
flags_to_update = {
    "RM_ROITrace": 0,  # set to 0 for .coor files, 3 for .roi files and 4 for .roi.tif
    "LE_CalcMethod": 3,  # 0 for raw data, 3 for dF/F
    # CTV_scalebar: True,
    # mv_individualScale: 2,
    # .....
}

# list of animals for which files are to be generated
animals = [
    #'ES_250724d_cal520_PN',
    #'LF_261119l_Cal520_PN.mdb',
    'LF_261030b_Cal520_PN.mdb'
]
# for lilith, we only allow a single value. Thus, the tuple 
# is used as a loop. I.e. (2, 4, 1) would loop over 2, then 4, then 1.
analyze_values_to_use=(1, 25, 55, 95, 135)

if __name__ == '__main__':

    # create a view object
    view_obj = view.VIEW()

    # load flags from yml file
    view_obj.update_flags_from_ymlfile(ymlfile)

    # update flags specified locally
    view_obj.update_flags(flags_to_update)

    # iterate over animals
    for animal in animals:
        print(f"Processing animal {animal}...")
        # collect all signal movies for the animal
        signal_movies = []

        # initialize view object with animal
        view_obj.initialize_animal(animal=animal)

        # iterate over measurements of the animal
        for this_analyze_value in analyze_values_to_use:
            print(f"Processing measurements with analyze value {this_analyze_value}...")
            # get measurements for the current animal with the specified analyze value
            measus = view_obj.get_measus_for_current_animal(analyze_values_to_use=(this_analyze_value,))
            print(f"Found {len(measus)} measurements with analyze value {this_analyze_value}.")
            for measu in view_obj.get_measus_for_current_animal(analyze_values_to_use=[this_analyze_value]):
                print(f"Processing measurement {measu}...")

                # load a measurement for the animal
                view_obj.load_measurement_data_from_current_animal(measu)

                # calculate signals
                view_obj.calculate_signals()

                # accumulate signal
                signal_movies.append(view_obj.p1.sig1)

                # save movie for the loaded data
                #view_obj.export_movie_for_current_measurement()

            # export all accumulated signal movies to a tiff file
            # signal_movies = [arr1, arr2, ..., arr23]
            big_stack = np.concatenate(signal_movies, axis=2)

            # get filename to save tiff
            tif_dir_path = view_obj.flags.get_animal_op_dir_path()
            tif_dir_path.mkdir(parents=True, exist_ok=True)
            # add CalcMethod to filename
            filename = f"{animal}_calc{view_obj.flags['LE_CalcMethod']}_{this_analyze_value}.tiff"
            op_filepath = (tif_dir_path / filename)
            

            print(f"Saving animal {animal} with shape {big_stack.shape}")
            write_tif_2Dor3D(big_stack, op_filepath, dtype=None, scale_data=False, labels=None)
            
            # export measurement list for the animal, only measurements with analyze=1 or -1
            filename = f"{animal}_calc{view_obj.flags['LE_CalcMethod']}_{this_analyze_value}.lst.xlsx"
            op_filepath = str(tif_dir_path / filename)
            print(f"Saving .lst file for animal {animal} as {filename}")
            # select only those that have been exported
            sub_measurements = view_obj.measurement_list.sub_select_based_on_analyze(analyze_values_accepted=[this_analyze_value])
            sub_measurements.write_to_list_file(lst_fle=op_filepath, columns2write=None)
            #                                        overwrite_old_values=overwrite_old_values)
    # backup this script and the yml file used next to the created GDMs
    #view_obj.backup_script_flags_configs_for_movies(files=[__file__, ymlfile])
