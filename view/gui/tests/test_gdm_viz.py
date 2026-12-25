# view/gui/tests/test_gdm_viz.py
from view import VIEW
from view.gui.gdm_visualization import GDMViz
from view.python_core.tests.common import initialize_test_yml_list_measurement


def test_gdm_viz_can_be_created(qtbot):
    test_yml, test_animal, test_measu = initialize_test_yml_list_measurement()

    vo = VIEW()
    vo.update_flags_from_ymlfile(test_yml)
    vo.load_measurement_data(animal=test_animal, measu=test_measu)
    vo.calculate_signals()

    window = GDMViz(p1=vo.p1, flags=vo.flags)   # your bug raised an AttributeError right here
    qtbot.addWidget(window)                     # pytest-qt closes the window after the test