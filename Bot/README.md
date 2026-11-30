# Poker Bot V1

Independent poker research agent for the local
virtual-chip Texas Hold'em game.

## Features

- Screen-based observation
- OpenCV template matching
- Tesseract OCR
- Monte Carlo simulation
- Rule-based decision making
- Bot versus informed human gameplay
- Bot versus bot gameplay
- Structured JSONL logging
- Training dataset generation

## Requirements

- Python 3.12
- Chromium through Playwright
- Tesseract OCR
- Original poker game's static card SVG assets

## Installation

```bash
pip install -r requirements.txt

python -m playwright install chromium
```

## Generate recognition templates

```bash
python -m assets.build_templates --source "../poker_game/assets/cards"
```

## Start bot

```bash
python main.py
```

Or:

```bash
python main.py --url http://127.0.0.1:8080 --room-id A92F45B821CD
```

## Testing

```bash
python -m pytest tests/ -v
```

## Important limitations

This is a rule-based research baseline, not a trained model.

It does not guarantee winning and is not a GTO solver.

It assumes a uniform distribution of unknown opponent cards.

OCR and template matching require calibration against the
actual rendered game interface.

The bot only operates in the local virtual-chip poker game.

Opponent cards remain unknown unless visibly revealed.

Training datasets separate pre-decision information from
post-decision outcomes.

The recorded behaviour-policy actions are not guaranteed
to be optimal training labels.


set "TESSERACT_CMD=C:\Users\abhigyansen\AppData\Local\Tesseract-OCR\tesseract.exe"
python -m assets.build_templates --source "../Game/assets/cards"


cd D:\PROJECTS\Poker\Game
py main.py

cd D:\PROJECTS\Poker\Bot
py main.py --url http://127.0.0.1:8080 --create --player-name PokerBot_01 --next-hand-delay 15

cd D:\PROJECTS\Poker\Bot
py main.py --url http://127.0.0.1:8080 --room-id 025BE696C367 --player-name PokerBot_02 --no-auto-next

