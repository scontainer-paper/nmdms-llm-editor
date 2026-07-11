# LLM Schema Editor

This repository contains the implementation of the visual Excel/CSV-to-schema editor and the workbooks and schemas used in the evaluation.

## Requirements

- Python 3.14 or later and [uv](https://docs.astral.sh/uv/)
- Node.js 24 and [fnm](https://github.com/Schniz/fnm)
- [pnpm](https://pnpm.io/)
- An OpenAI-compatible local LLM service

## Run the application

Open two PowerShell terminals from the repository root.

### Backend

```powershell
cd .\Implementation\backend
uv sync
$env:DCAI_LLM_API_URL = "http://127.0.0.1:<port>/v1/chat/completions"
$env:DCAI_LLM_MODEL = "<your-model-name>"
# Set DCAI_LLM_API_KEY only if the local service requires authentication.
uv run python manage.py migrate
uv run python manage.py runserver 127.0.0.1:8010
```

### Frontend

```powershell
cd .\Implementation\frontend
fnm use 24
pnpm install
$env:VITE_DCAI_API_BASE_URL = "http://127.0.0.1:8010/demo/editor/api"
pnpm dev --host 127.0.0.1 --port 5174
```

Open `http://127.0.0.1:5174` in a browser. The editor accepts Excel and CSV files. For a production frontend build, run `pnpm build` in `Implementation/frontend`.

## Evaluation data

The remaining folders contain the workbooks and schemas used in the evaluation.

## Source Datasets

- `01_mg_twin_nucleation`: Dataset used in the publication entitled "Application of machine learning to assess the influence of microstructure on twin nucleation in Mg alloys". Source: https://zenodo.org/records/10225600. DOI: 10.5281/zenodo.10225600.
- `02_obelix_solid_electrolytes`: OBELiX: An Experimental Ionic Conductivity Dataset. Source: https://github.com/NRC-Mila/OBELiX. DOI: 10.48550/arXiv.2502.14234.
- `03_concrete_strength`: Concrete Compressive Strength. Source: https://archive.ics.uci.edu/dataset/165/concrete+compressive+strength.
- `04_air_quality`: Air Quality. Source: https://archive.ics.uci.edu/dataset/360/air+quality.
- `05_epa_rsei_chemical`: EPA RSEI Chemical Table. Source: https://www.epa.gov/rsei/rsei-data-dictionary-chemical-data.
- `06_cirrhosis_survival`: Cirrhosis Patient Survival Prediction. Source: https://archive.ics.uci.edu/dataset/878/cirrhosis+patient+survival+prediction+dataset-1.

## Folder Structure

Each dataset folder contains:

- `01_original_excel/source.xlsx`: the original workbook used as input.
- `02_schemas/edited_schema.json`: the reviewed schema used as the starting schema in the existing-schema update experiment.
- `02_schemas/llm_output_schema.json`: the schema draft produced by the LLM workflow in the blank-schema experiment.
- `03_modified_excel_for_existing_schema_update/`: modified workbooks for the existing-schema update experiment. `removed.xlsx` removes existing columns, `new.xlsx` adds new columns, `changed.xlsx` changes selected headers or requiredness evidence, and `combined.xlsx` combines those changes.
- `04_field_descriptions/`: field descriptions or dataset metadata files used for evaluation review.
