# ruff: noqa: E402
from pathlib import Path
from types import SimpleNamespace

from scripts.demo_d01.common import setup_imports

setup_imports()
from scripts.demo_d01.studio import Studio


class ResultPane:
    add_record = Studio.add_record
    reset_results_for_photo = Studio.reset_results_for_photo

    def __init__(self):
        self.photo = 'current.jpg'
        self.result_photo = self.photo
        self.records = []
        self.result_index = -1
        self.empty_result = object()
        self.display = None
        self.stack = SimpleNamespace(setCurrentWidget=lambda value: setattr(self, 'display', value))
        self.result_note = SimpleNamespace(setText=lambda text: setattr(self, 'note', text))

    def photo_identity(self):
        return self.photo

    def update_format_buttons(self):
        pass

    def show_record(self, index):
        self.result_index = index


def test_next_output_replaces_prior_model_result():
    s = ResultPane()
    s.add_record(Path('old/final.svg'), 'Old SVG', Path('old'), 'old-settings')
    s.add_record(Path('current/final.svg'), 'Current SVG', Path('current'), 'current-settings')
    assert [r['path'] for r in s.records] == [str(Path('current/final.svg'))]
    assert s.result_index == 0


def test_current_png_svg_pair_does_not_grow_on_repeated_results():
    s = ResultPane()
    for _ in range(4):
        s.add_record(Path('current/original.png'), 'PNG', Path('current'), 'current-settings')
        s.add_record(Path('current/final.svg'), 'SVG', Path('current'), 'current-settings')
    assert len(s.records) == 2
    assert {Path(r['path']).suffix for r in s.records} == {'.svg', '.png'}


def test_late_results_and_internal_references_do_not_enter_current_pane():
    s = ResultPane()
    s.add_record('current.svg', 'Current', 'current', 'current-settings')
    before = s.records.copy()
    s.add_record('old.svg', 'Late', 'old', 'old-settings', select=False)
    s.add_record('shaded.png', 'Internal reference', 'current', 'current-settings', select=False)
    assert s.records == before


def test_changing_photo_clears_visible_results():
    s = ResultPane()
    s.add_record('current.svg', 'Current', 'current', 'current-settings')
    s.photo = 'next.jpg'
    s.reset_results_for_photo()
    assert s.records == [] and s.result_index == -1
    assert s.display is s.empty_result
    assert 'No output' in s.note
