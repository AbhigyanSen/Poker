import os
import pytest
from playwright.sync_api import sync_playwright
from agent.controller import GameController
from config import BotConfig


@pytest.fixture
def controller():
    with sync_playwright() as playwright:
        options = {'headless': True}
        if os.getenv('PLAYWRIGHT_CHROMIUM_EXECUTABLE'):
            options['executable_path'] = os.environ['PLAYWRIGHT_CHROMIUM_EXECUTABLE']
        browser = playwright.chromium.launch(**options)
        try:
            controller = GameController(BotConfig())
            controller.page = browser.new_page()
            yield controller
        finally:
            browser.close()


def test_join_and_wait_for_opponent(controller):
    controller.page.set_content('''
        <input placeholder="Enter your name">
        <input placeholder="Enter the room ID">
        <button onclick="setTimeout(() => {
            document.body.innerHTML = '<div class=poker-room-id>Room: ABCDEF123456</div><div class=poker-game-stage>Waiting for opponent</div>';
            setTimeout(() => document.querySelector('.poker-game-stage').textContent = 'Pre-Flop', 300);
        }, 100)">Join Existing Game</button>
    ''')
    assert controller.join_room('ABCDEF123456') == 'ABCDEF123456'
    controller.wait_for_opponent()
    assert controller.page.locator('.poker-game-stage').inner_text() == 'Pre-Flop'


def test_create_room(controller):
    controller.page.set_content('''
        <input placeholder="Enter your name">
        <button onclick="document.body.innerHTML = '<div class=poker-room-id>Room: ABCDEF123456</div>'">Create New Game</button>
    ''')
    assert controller.create_room() == 'ABCDEF123456'


def test_join_rejection(controller):
    controller.page.set_content('''
        <input placeholder="Enter your name">
        <input placeholder="Enter the room ID">
        <div class="poker-room-error"></div>
        <button onclick="document.querySelector('.poker-room-error').textContent = 'Game room not found.'">Join Existing Game</button>
    ''')
    with pytest.raises(RuntimeError, match='Game room not found'):
        controller.join_room('ABCDEF123456')


def test_wrong_room(controller):
    controller.page.set_content('<div class="poker-room-id">Room: ABCDEF123456</div>')
    with pytest.raises(RuntimeError, match='Expected room'):
        controller._wait_for_room('000000000000')
