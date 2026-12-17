from PySide6.QtGui import QColor, QImage

from core.app import MusicWidgetApp
from interface import design
from interface.library import GROUPS, NAME
from music.metadata import extract
from tests.fakes import FakeClient, audio_message


def test_dominant_color_prefers_vivid_pixels():
    image = QImage(40, 40, QImage.Format_RGB32)
    image.fill(QColor(30, 30, 30))
    for x in range(10, 30):
        for y in range(10, 30):
            image.setPixelColor(x, y, QColor(230, 40, 40))
    color = design.dominant_color(QImage(image))
    assert color.red() > color.blue() + 40


def test_dominant_color_of_missing_image_is_default(qapp):
    assert design.dominant_color("/nope.png").name() == QColor(design.DEFAULT_ACCENT).name()


def test_slider_and_toggle_api(qapp):
    slider = design.GlowSlider(100)
    seen = []
    slider.valueChanged.connect(seen.append)
    slider.setRange(20, 100)
    slider.setValue(5)
    assert slider.value() == 20
    slider.setValue(60)
    slider.setValue(60)
    assert seen == [60] and slider.maximum() == 100 and not slider.isSliderDown()
    toggle = design.Toggle(False)
    toggle.setChecked(True)
    assert toggle.isChecked()


def test_cover_cache_and_placeholder(qapp):
    first = design.cover("", 44, 9, "Titre")
    assert first.width() >= 44 and design.cover("", 44, 9, "Titre").cacheKey() == first.cacheKey()


def test_main_window_groups_grid_and_volume_sync(qapp, data):
    app = MusicWidgetApp(client_factory=FakeClient)
    app.db.set("auto_lyrics", False)
    app.db.upsert_tracks([extract(audio_message(i, title=f"T{i}", performer="Art"))
                          for i in (1, 2)])
    library = app.library
    library.open_tab("library")
    root = next(library.tree.topLevelItem(i) for i in range(library.tree.topLevelItemCount())
                if library.tree.topLevelItem(i).data(0, NAME) == "Artistes")
    library.tree.setCurrentItem(root)
    assert "Artistes" in GROUPS and library.grid.count() == root.childCount() == 1
    library._open_group(library.grid.item(0))
    assert library.model.filters["artist"] == "Art" and library.model.rowCount() == 2
    assert library.back.isVisibleTo(library)
    app.set_volume(33)
    assert library.nowbar.volume.value() == 33
    library.open_tab("queue")
    assert library.stack.currentIndex() == 1 and library.nav[1].isChecked()
    library.search.setText("zzz")
    library.open_tab("library")
    library.refresh()
    assert library.content.currentWidget() is library.empty
    app.shutdown()
