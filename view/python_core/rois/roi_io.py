import logging
import typing
from abc import ABC, abstractmethod
from pathlib import Path

import numpy as np

from view.python_core.areas import AreaMaskIO
from view.python_core.flags import FlagsManager
from view.python_core.io import read_tif_2Dor3D
from view.python_core.paths import check_get_file_existence_in_folder
from view.python_core.rois.idl_rois import SquareIDLROIData, TIFFIDLROIData
from view.python_core.rois.iltis_rois.text_based import (
    BaseTextROIData,
    CircleILTISROIData,
    PolygonILTISROIData,
)
from view.python_core.rois.iltis_rois.tiff_based import SpatialFootprintROIData
from view.python_core.rois.napari_rois import NAPARIShapeROIData
from view.python_core.rois.non_file_based_rois import UniformROIData


class BaseROIIO(ABC):
    def __init__(self):

        super().__init__()

    @classmethod
    @abstractmethod
    def read(
        cls, flags: FlagsManager, measurement_label: str = ""
    ) -> typing.Tuple[dict, str]:

        pass  # to be implemented in subclass


class ROIFileIO(BaseROIIO, ABC):
    def __init__(self):

        super().__init__()

    @classmethod
    def read(
        cls, flags: FlagsManager, measurement_label: str = ""
    ) -> typing.Tuple[dict, str]:
        """
        Read ROI data from a ROI file indicated by <flags> and optionally <measurement_label>
        :param flags: view flags object
        :param measurement_label: str, optional
        :return: roi_data_dict, roi_file
        roi_data_dict: dict with roi labels as keys and ROI Data objects as values
        roi_file: str, name of the file from which ROI data was read
        """

        parent_folders = cls.get_parent_dirs(flags)

        for parent_folder in parent_folders:
            roi_file = check_get_file_existence_in_folder(
                folder=parent_folder,
                possible_extensions=[cls.get_extension()],
                stems=flags.get_file_stem_hierarchy(measurement_label),
            )
            if roi_file is not None:
                break
        else:
            raise FileNotFoundError(
                f"Could not find a ROI file\nin any of {parent_folders}\nfor animal={flags['STG_ReportTag']}\nand measurement_label={measurement_label}\nwith extension={cls.get_extension()}"
            )

        logging.getLogger("VIEW").info(
            "Loading current ROI data", extra={"roi_file": roi_file}
        )
        roi_data_list = cls.read_roi_file(roi_file, flags)

        # look for duplicate labels and issue warning
        roi_data_dict = {}
        for roi_data in roi_data_list:
            if roi_data.label in roi_data_dict:
                logging.getLogger("VIEW").warning(
                    "Multiple glomeruli found. Ignoring the second one",
                    extra={"label": roi_data.label, "roi_file": roi_file},
                )

            roi_data_dict[roi_data.label] = roi_data

        return roi_data_dict, roi_file

    @classmethod
    @abstractmethod
    def get_extension(cls):

        raise NotImplementedError

    @classmethod
    @abstractmethod
    def read_roi_file(
        cls, roi_file, flags
    ) -> list[BaseTextROIData | SpatialFootprintROIData]:

        raise NotImplementedError

    @classmethod
    @abstractmethod
    def write(cls, filename, roi_datas):

        raise NotImplementedError

    @classmethod
    def get_parent_dirs(cls, flags):

        return [flags.get_coor_dir_str()]


class IDLCoorFileIO(ROIFileIO):
    def __init__(self):
        super().__init__()

    @classmethod
    def get_extension(cls):

        return ".coor"

    @classmethod
    def read_roi_file(cls, roi_file, flags) -> list[SquareIDLROIData]:
        """
        Read coor file and return a list of objects containing information of square ROIs in it.
        :param roi_file: str, path to a coor file on the file system
        :param flags: view flags object
        :return: list of SquareIDLROIData objects
        """
        with open(roi_file) as fh:
            text_lines = fh.readlines()

        n_rois = int(text_lines[0])
        assert len(text_lines) - 1 >= n_rois, (
            f"The number of ROIs indicated in the first line exceeds the number"
            f"of ROI lines that follow in {roi_file}"
        )
        roi_data = []
        for roi_ind in range(n_rois):
            roi = SquareIDLROIData.read_from_text_line(text_lines[1 + roi_ind])
            roi.half_width = flags["RM_Radius"]
            roi.roi_file = roi_file
            roi_data.append(roi)

        return roi_data

    @classmethod
    def write(cls, filename, roi_datas):

        raise NotImplementedError


class IDLAREAFileIO(ROIFileIO):
    def __init__(self):
        super().__init__()

    @classmethod
    def get_extension(cls):

        return ".Area"

    @classmethod
    def read_roi_file(cls, roi_file, flags) -> list[TIFFIDLROIData]:
        """
        Read IDL AREA file and return a list with one SpatialFootprintROIData object
        :param roi_file: str, path to a AREA file on the file system
        :param flags: view flags object
        :return: list of one SpatialFootprintROIData object
        """

        idl_tiff_frame = AreaMaskIO().read_footprint(roi_file)

        roi_data = TIFFIDLROIData(idl_tiff_frame=idl_tiff_frame, label="Area0")
        return [roi_data]

    @classmethod
    def write(cls, filename, roi_datas):
        raise NotImplementedError

    @classmethod
    def get_parent_dirs(cls, flags):
        return [flags.get_area_dir_str(), flags.get_coor_dir_str()]


class ILTISTextROIFileIO(ROIFileIO):
    def __init__(self):

        super().__init__()

    @classmethod
    def get_extension(cls):

        return ".roi"

    @classmethod
    def read_roi_file(cls, roi_file, flags) -> list[BaseTextROIData]:
        """
        Read .roi file and return information as list of roi objects
        :param roi_file: str, path to a AREA file on the file system
        :param flags: view flags object
        :return: list of roi objects, belonging to one of the classes: PolygonILTISROIData, CircleILTISROIData
        """
        with open(roi_file) as fh:
            text_lines = fh.readlines()

        roi_data = []
        for text_line in text_lines:
            if text_line.startswith("circle"):
                class_to_use = CircleILTISROIData
            elif text_line.startswith("polygon"):
                class_to_use = PolygonILTISROIData
            else:
                raise NotImplementedError

            roi_data.append(class_to_use.read_from_text_line(text_line))

        return roi_data

    @classmethod
    def write(cls, filename: str, roi_datas: list):
        """
        Write information in ROIs <roi_datas> into the file <filename> as text.
        :param filename: str, path of a file on filesystem
        :param roi_datas: list of objects, belonging to one of the classes: PolygonILTISROIData, CircleILTISROIData
        :return: None
        """
        lines_to_write = [
            roi_data.write_to_text_line() for roi_data in roi_datas
        ]

        with open(filename, "w") as fh:
            fh.writelines(lines_to_write)


class ILTISTiffROIFileIO(ROIFileIO):
    def __init__(self):

        super().__init__()

    @classmethod
    def read(
        cls, flags: FlagsManager, measurement_label: str = "", labels=()
    ) -> typing.Tuple[dict, str]:
        """
        Read ROI data from a ROI file indicated by <flags> and optionally <measurement_label>
        :param flags: view flags object
        :param measurement_label: str, optional
        :param labels: iterable, of str. Must have same number of elements as the number of pages in <file>
        :return: roi_data_dict, roi_file
        roi_data_dict: dict with roi labels as keys and ROI Data objects as values
        roi_file: str, name of the file from which ROI data was read
        """
        roi_data_dict_temp, roi_file = super().read(
            flags=flags, measurement_label=measurement_label
        )

        roi_data_dict = {}
        if len(labels) == 0:
            roi_data_dict = roi_data_dict_temp
        elif len(labels) == len(roi_data_dict_temp):
            for label, (_roi_label, roi_data) in zip(
                labels, roi_data_dict_temp.items(), strict=True
            ):
                roi_data.label = label
                roi_data_dict[label] = roi_data
        else:
            logging.getLogger("VIEW").warning(
                "The specified tiff roi file has a different number of labels than specified",
                extra={
                    "roi_file": roi_file,
                    "number of labels in roi file": len(roi_data_dict_temp),
                    "number of labels specified": len(labels),
                },
            )
            roi_data_dict = roi_data_dict_temp

        return roi_data_dict, roi_file

    @classmethod
    def get_extension(cls):

        return ".roi.tif"

    @classmethod
    def read_roi_file(cls, roi_file, flags) -> list[SpatialFootprintROIData]:
        """
        Read spatial footprints of ROIs in the tiff file <file>. Spatial footprints are individually normalized by
        dividing by their maximum pixel values and all pixels with value lower than <thresh> will be considered to
        belong to the ROI.
        :param roi_file: str, path to a TIFF file on file system
        :param flags, view flags object
        :returns: list, of SpatialFootprintROIData
        """

        roi_footprints, labels = read_tif_2Dor3D(roi_file, return_3D=True)

        if labels is None:
            labels = [str(x) for x in range(roi_footprints.shape[2])]

        roi_data = []

        for roi_ind, label in enumerate(labels[: roi_footprints.shape[2]]):
            roi = SpatialFootprintROIData(
                spatial_footprint=roi_footprints[:, :, roi_ind],
                thresh=flags["RM_ROIThreshold"],
                label=label,
            )
            roi_data.append(roi)

        return roi_data

    @classmethod
    def write(cls, filename, roi_datas):

        raise NotImplementedError


class ILTISAreaROIFileIO(ILTISTiffROIFileIO):
    def __init__(self):

        super().__init__()

    @classmethod
    def get_extension(cls):

        return ".area.tif"

    @classmethod
    def write(cls, filename, roi_datas):
        raise NotImplementedError

    @classmethod
    def get_parent_dirs(cls, flags):
        return [flags.get_area_dir_str(), flags.get_coor_dir_str()]


# ----------------------------------------------------------------------------------------------------------------
# napari: files written with  File > Save Selected Layer(s)  (labels layer: .tif/.tiff, shapes layer: .csv)
# ----------------------------------------------------------------------------------------------------------------
def read_napari_names(
    roi_file: str, roi_extension: str, names_extension: str
) -> dict:
    """
    napari does not save names in its labels/shapes files. They can be given in an optional text file next to the
    ROI file: same name, but ending with <names_extension> instead of <roi_extension>. The labels and the shapes
    reader use different names files, since label 1 and shape 1 are not the same ROI. It is a csv with the header
    line 'index,name': for labels, index = the label value; for shapes, index = the shape index (the 'index'
    column of the shapes csv). ROIs without an entry keep their number as label.
    :return: dict, str(index) -> name
    """
    import pandas as pd

    names_file = str(roi_file)[: -len(roi_extension)] + names_extension
    if not Path(names_file).exists():
        return {}

    table = pd.read_csv(names_file, dtype=str, skipinitialspace=True)
    names = {}
    for index, name in zip(table["index"], table["name"]):
        if isinstance(name, str) and name.strip():
            names[str(int(index))] = name.strip()
    logging.getLogger("VIEW").info(
        "Loading napari ROI names", extra={"names_file": names_file}
    )
    return names


class NAPARIlabelsIO(ILTISTiffROIFileIO):
    """
    Reads a napari *labels* layer saved as a tiff: a 2D integer image, 0 = background, every other value = one ROI.
    The ROI label is the integer value as text ('1', '2', ...), or the name from the optional names file
    <stem>.labels_names.csv (see read_napari_names), unless <labels> is given to read(), see ILTISTiffROIFileIO.read. A value may consist of several separate pieces; they form ONE ROI.
    """

    def __init__(self):
        super().__init__()

    @classmethod
    def get_extension(cls):
        return ".napari_labels.tiff"  # provisional name, adapt to your convention

    @classmethod
    def get_names_extension(cls):
        return ".labels_names.csv"  # optional file with ROI names, see read_napari_names

    @classmethod
    def read_roi_file(cls, roi_file, flags) -> list[SpatialFootprintROIData]:
        import tifffile

        label_image = np.squeeze(tifffile.imread(roi_file))
        if label_image.ndim != 2:
            raise NotImplementedError(
                f"Only 2D napari labels are supported, but {roi_file} has shape {label_image.shape}"
            )

        names = read_napari_names(
            roi_file, cls.get_extension(), cls.get_names_extension()
        )
        roi_data = []
        for value in np.unique(label_image):
            if value == 0:
                continue
            roi = SpatialFootprintROIData(
                spatial_footprint=(label_image == value).astype(float),
                thresh=100,  # a PERCENTILE (0-100): 100 = only the pixels at the maximum of the normalised
                # footprint, i.e. exactly the pixels of this label (the footprint is binary)
                label=names.get(str(value), str(value)),
            )
            roi.roi_file = roi_file
            roi_data.append(roi)

        if len(roi_data) == 0:
            logging.getLogger("VIEW").warning(
                "napari labels file contains no ROI (all pixels are 0)",
                extra={"roi_file": roi_file},
            )
        return roi_data


class NAPARIshapesIO(ILTISTiffROIFileIO):
    """
    Reads a napari *shapes* layer saved as csv (columns index, shape-type, vertex-index, axis-0, axis-1).
    Polygons, rectangles and ellipses become NAPARIShapeROIData objects, in the order of the file. The ROI label is
    the shape index as text ('0', '1', ...), or the name from the optional names file <stem>.shapes_names.csv (see read_napari_names), unless
    <labels> is given to read(), see ILTISTiffROIFileIO.read.
    Lines and paths are not areas and raise an error. The csv does not contain the image size, but it is not needed
    here: the mask is computed when the frame size is known.
    """

    def __init__(self):
        super().__init__()

    @classmethod
    def get_extension(cls):
        return ".napari_shapes.csv"  # provisional name, adapt to your convention

    @classmethod
    def get_names_extension(cls):
        return ".shapes_names.csv"  # optional file with ROI names, see read_napari_names

    @classmethod
    def read_roi_file(cls, roi_file, flags) -> list[NAPARIShapeROIData]:
        import pandas as pd

        table = pd.read_csv(roi_file)
        names = read_napari_names(
            roi_file, cls.get_extension(), cls.get_names_extension()
        )

        roi_data = []
        for index, shape_table in table.groupby("index", sort=True):
            shape_table = shape_table.sort_values("vertex-index")
            roi = NAPARIShapeROIData(
                label=names.get(str(index), str(index)),
                vertices=shape_table[["axis-0", "axis-1"]].to_numpy(dtype=float),
                shape_type=shape_table["shape-type"].iloc[0],
            )
            roi.roi_file = roi_file
            roi_data.append(roi)
        return roi_data


class NonFileUniformROIIO(BaseROIIO):
    def __init__(self):

        super().__init__()

    @classmethod
    def read(cls, flags: FlagsManager, measurement_label: str = ""):
        """
        returns a one member dict with a fake label as key and a fake ROI data object representing uniform ROI covering
        the entire frame
        :param flags: view flags object
        :param measurement_label: str, optional
        :return: roi_data_dict, roi_file
        roi_data_dict: dict with roi labels as keys and ROI Data objects as values
        roi_file: str, name of the file from which ROI data was read
        """

        logging.getLogger("VIEW").info("Create fictive uniform ROI data")
        roi_data = UniformROIData()
        roi_data_dict = {roi_data.label: roi_data}

        return roi_data_dict, None


def get_roi_io_class(RM_ROITrace):

    if RM_ROITrace == 0:
        io_class = IDLCoorFileIO

    elif RM_ROITrace == 2:
        io_class = IDLAREAFileIO

    elif RM_ROITrace == 3:
        io_class = ILTISTextROIFileIO

    elif RM_ROITrace == 4:
        io_class = ILTISTiffROIFileIO

    elif RM_ROITrace == 5:
        io_class = ILTISAreaROIFileIO

    elif RM_ROITrace == 6:
        io_class = NonFileUniformROIIO

    elif RM_ROITrace == 7:
        io_class = NAPARIlabelsIO

    elif RM_ROITrace == 8:
        io_class = NAPARIshapesIO

    else:
        io_class = NonFileUniformROIIO
        # raise NotImplementedError(f"RM_ROITrace={RM_ROITrace}")
        # Aug 2025: do not raise an error, just return the non-file based IO class

    logging.getLogger("VIEW").info(
        "Class selected based on RM_ROITrace",
        extra={"class name": io_class.__name__, "RM_ROITrace": RM_ROITrace},
    )

    return io_class


def get_roi_io_class_from_file_path(file_path: str):

    for io_class in [
        IDLCoorFileIO,
        IDLAREAFileIO,
        ILTISTextROIFileIO,
        ILTISTiffROIFileIO,
        ILTISAreaROIFileIO,
        NAPARIlabelsIO,
        NAPARIshapesIO,
    ]:
        if file_path.endswith(io_class.get_extension()):
            return io_class

    raise NotImplementedError(f"File extension not recognized: {file_path}")
