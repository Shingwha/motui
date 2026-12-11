"""Animated and input-driven Signal Lab scene contracts."""

from __future__ import annotations

from motui.core import KeyEvent, MouseEvent
from motui.runtime import Application

from motui_demo import Showcase, scene_text
from motui_demo.sections.motion import MotionScene
from motui_demo.sections.splash import SplashScene
from motui_demo.sections.terminal import TerminalScene


def test_splash_preview_remix_boundary_and_launch() -> None:
    assert "ASSEMBLING THE SIGNAL" in scene_text("splash", phase=0)
    assert "GIVE THE TERMINAL A PULSE" in scene_text("splash", phase=240)
    showcase = Showcase("splash", phase=240)
    app = Application(showcase)
    showcase.attach(app)
    app.dispatch(KeyEvent("space"))
    scene = showcase.children[0]
    assert isinstance(scene, SplashScene)
    assert scene._pending_remix == 1
    assert "REMIX QUEUED" in "\n".join(row.text for row in app.render_surface(100, 30).rows)
    for _ in range(480):
        showcase.tick()
    assert scene._remix == 1
    app.dispatch(KeyEvent("enter"))
    assert showcase.scene.get() == "menu"


def test_motion_judgment_pause_and_reset() -> None:
    showcase = Showcase("motion", phase=84)
    app = Application(showcase)
    showcase.attach(app)
    app.render_surface(100, 30)
    scene = showcase.children[0]
    assert isinstance(scene, MotionScene)
    assert scene.rings
    app.dispatch(KeyEvent("space"))
    assert scene.score == 300
    assert scene.hits == 1
    assert scene.attempts == 1
    app.dispatch(KeyEvent("p"))
    assert scene.paused is True
    phase = scene._game.phase
    for _ in range(30):
        showcase.tick()
    assert scene._game.phase == phase
    app.dispatch(KeyEvent("r"))
    assert scene.score == 0
    assert scene.paused is True
    app.dispatch(KeyEvent("p"))
    assert scene.paused is False


def test_terminal_keyboard_mouse_feed_and_enter_reset() -> None:
    showcase = Showcase("terminal")
    app = Application(showcase)
    showcase.attach(app)
    app.render_surface(100, 30)
    scene = showcase.children[0]
    assert isinstance(scene, TerminalScene)
    app.dispatch(KeyEvent("right"))
    app.dispatch(KeyEvent("down"))
    app.dispatch(KeyEvent("enter"))
    assert scene.feed[-1] == "enter (1, 1)"
    app.dispatch(MouseEvent(button="left", x=10, y=5, kind="press"))
    app.dispatch(MouseEvent(button="none", x=10, y=5, kind="release"))
    assert scene.feed[-1] == "click (10, 5)"
    for _ in range(5):
        app.dispatch(KeyEvent("space"))
    assert len(scene.feed) == 4
    showcase.switch("terminal")
    assert scene.feed == ()
    assert scene._cursor.x == 10
    assert scene._cursor.y == 5
