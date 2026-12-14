# Datasets

Nothing here is real data. Both folders are generated and gitignored; regenerate them with:

```bash
docker compose --profile test run --rm -v ./scripts:/app/scripts -v ./datasets:/app/datasets \
  tests python scripts/generate_dataset.py --benchmark-pages 1000
```

- `generated/`: 27 labelled files (PDF, PNG, JPEG, TIFF, XLSX, CSV) and their ground truth: `ground_truth.json` for the whole set and `ground_truth/<file>.json` per document.
- `benchmark/`: `large_1000.pdf` (1,000 pages, about 12% scanned) and `large_1000.truth.json` with every invoice's page range and fields.

The default seed is 20261214. The same seed gives the same ground truth, page text and rendered pages; PDF and XLSX bytes differ between runs only in file IDs and timestamps. What each file tests: `docs/evaluation_report.md`.
