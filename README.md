# PokeVault

Scan Pokémon cards with your webcam and build a personal collection library sorted by element type.

PokeVault reads the card name and collector number with OCR, looks the card up on the [Pokémon TCG API](https://pokemontcg.io/), and saves it to a local SQLite database. No account or API key required.

## Features

- **Webcam scanner** – hold a card inside the on-screen frame and press `Space` to scan
- **OCR identification** – extracts the card name and collector number using RapidOCR
- **Manual search** – type a card name if the scan can't read it
- **Print picker** – choose the correct set/print from the matches before adding
- **Library by element** – filter your collection by Fire, Water, Grass, Lightning, Psychic, and more
- **Quantity tracking** – duplicate scans increase the card count
- **Estimated value** – shows market prices from TCGplayer data where available
- **Fully local storage** – your library lives in a SQLite database on your machine

## Tech stack

PySide6 (UI) · OpenCV (camera) · RapidOCR (text recognition) · SQLite (storage) · pokemontcg.io (card data)

## Installation

Requires Python 3.9+ and a webcam.

```bash
git clone https://github.com/<your-username>/pokevault.git
cd pokevault
pip install -r requirements.txt
```

## Usage

```bash
python app.py
```

1. Hold a card flat inside the yellow frame, with minimal glare.
2. Press `Space` or click **Scan card**.
3. If several prints match, pick the right one from the dropdown.
4. Click **Add to library**.
5. Open the **Library** tab to browse, filter by element, or remove cards.

You can also type a card name in the search box instead of scanning.

## Configuration

| Setting | Where | Description |
|---|---|---|
| `CAM_INDEX` | `app.py` | Camera device index (default `0`). Change it if you have multiple cameras. |
| `POKEMONTCG_API_KEY` | environment variable | Optional. Raises the pokemontcg.io rate limit. |

Data (library database and cached card images) is stored in `~/.pokevault/`.

## Tips for better scans

- Use even lighting and avoid glare on holographic cards
- Keep the card flat and aligned with the frame
- Make sure the card name at the top and the number at the bottom (e.g. `025/165`) are visible
- Fall back to manual search if OCR struggles

## Troubleshooting

- **Camera doesn't start** – try a different `CAM_INDEX` and make sure no other app is using the webcam.
- **"No match" error** – improve lighting or search by name.
- **Slow first scan** – RapidOCR loads its models on first use.

## Disclaimer

PokeVault is an unofficial fan project and is not affiliated with Nintendo, The Pokémon Company, or pokemontcg.io. Pokémon and Pokémon card imagery are trademarks of their respective owners. Prices are estimates and may not reflect actual market value.

## License

Add a license of your choice (e.g. MIT) before publishing.
