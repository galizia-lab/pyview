import logging
import typing

import numpy as np

from view.python_core.rois.base_classes import BaseROIData


def pixels_in_polygon(vertices_rc: np.ndarray, frame_size: tuple) -> np.ndarray:
    """
    Boolean mask of the pixels whose CENTRE lies inside a polygon (even-odd rule). Pixel (r, c) has its centre at the
    coordinate (r, c), which is napari's convention, so the result is the same as napari's own Shapes.to_masks().
    :param vertices_rc: array (n, 2), columns = (row, column) = napari's (axis-0, axis-1)
    :param frame_size: (n_rows, n_columns)
    """
    mask = np.zeros(frame_size, dtype=bool)
    r0 = max(int(np.floor(vertices_rc[:, 0].min())), 0)
    r1 = min(int(np.ceil(vertices_rc[:, 0].max())), frame_size[0] - 1)
    c0 = max(int(np.floor(vertices_rc[:, 1].min())), 0)
    c1 = min(int(np.ceil(vertices_rc[:, 1].max())), frame_size[1] - 1)
    if r1 < r0 or c1 < c0:
        return mask

    rr, cc = np.mgrid[r0 : r1 + 1, c0 : c1 + 1]
    inside = np.zeros(rr.shape, dtype=bool)
    nxt = np.roll(vertices_rc, -1, axis=0)
    for (ra, ca), (rb, cb) in zip(vertices_rc, nxt):
        if ra == rb:  # edge parallel to the column axis never crosses a row-line
            continue
        crosses = (ra > rr) != (rb > rr)
        c_at_row = ca + (rr - ra) * (cb - ca) / (rb - ra)
        inside ^= crosses & (cc < c_at_row)
    mask[r0 : r1 + 1, c0 : c1 + 1] = inside
    return mask


def pixels_in_ellipse(corners_rc: np.ndarray, frame_size: tuple) -> np.ndarray:
    """
    Boolean mask for a napari ellipse. napari stores the 4 corners of the (possibly rotated) rectangle around the
    ellipse, in order around the rectangle.
    """
    centre = corners_rc.mean(axis=0)
    u = (corners_rc[1] - corners_rc[0]) / 2  # half-edge vectors = the two (perpendicular) half-axes
    v = (corners_rc[2] - corners_rc[1]) / 2
    rr, cc = np.mgrid[0 : frame_size[0], 0 : frame_size[1]]
    d = np.stack([rr - centre[0], cc - centre[1]], axis=-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        x = (d @ u) / (u @ u)  # position along each half-axis, 1 = on the ellipse
        y = (d @ v) / (v @ v)
    return (x**2 + y**2) <= 1.0


class NAPARIShapeROIData(BaseROIData):
    """
    One shape of a napari shapes layer (polygon, rectangle or ellipse). Like PolygonILTISROIData, the mask is computed
    only when the frame size is known (get_boolean_mask), so the file reader does not need the image size.

    Coordinates are napari's: (axis-0, axis-1) = (row, column) = indices of the frame array, no flipping.
    """

    def __init__(
        self,
        label: str,
        vertices: typing.Iterable,
        shape_type: str = "polygon",
        basic_text_description: str = "A napari shape ROI",
    ):
        """
        :param label: str, unique identifier for the ROI
        :param vertices: array-like (n, 2) of (axis-0, axis-1) coordinates, as in napari's shapes csv
        :param shape_type: 'polygon', 'rectangle' or 'ellipse'
        """
        super().__init__(label, basic_text_description)
        if shape_type not in ("polygon", "rectangle", "ellipse"):
            raise NotImplementedError(
                f"napari shape type '{shape_type}' is not an area. Use polygon, rectangle or ellipse."
            )
        self.vertices = np.asarray(vertices, dtype=float)
        self.shape_type = shape_type

    def get_boolean_mask(self, frame_size: typing.Iterable[int]) -> np.ndarray:
        """
        Returns a boolean numpy array of shape <frame_size>, True for all pixels inside the shape
        :param frame_size: 2-member iterable of ints, (n_rows, n_columns) = (format_x, format_y) of the p1 object
        """
        frame_size = tuple(int(x) for x in frame_size)
        if (
            self.vertices.min() < 0
            or self.vertices[:, 0].max() > frame_size[0] - 1
            or self.vertices[:, 1].max() > frame_size[1] - 1
        ):
            logging.getLogger("VIEW").warning(
                "napari shape reaches outside the frame, it is cut at the border. Wrong image size or orientation?",
                extra={"label": self.label, "frame_size": frame_size, "roi_file": self.roi_file},
            )
        if self.shape_type == "ellipse":
            return pixels_in_ellipse(self.vertices, frame_size)
        return pixels_in_polygon(self.vertices, frame_size)

    def get_text_description(self, frame_size):
        return (
            f"File: {self.roi_file}; Pixels: {self.get_boolean_mask(frame_size).sum()}; "
            f"Label;{self.label};{self.basic_text_description}"
        )

    def to_napari_shape_vertices_and_type(
        self, frame_size: tuple[int, int]
    ) -> typing.Tuple[list, str]:
        """Vertices and type for napari, same interface as the text based ROIs. No conversion necessary."""
        return self.vertices.tolist(), self.shape_type
