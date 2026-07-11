# DCAI Template Editor

Standalone Vue frontend for the schema editor prototype.

## Run

Use Node 24 through `fnm`. The frontend has its own `.node-version`, so entering this directory and running `fnm use` should select the right runtime.

```bash
fnm use 24
npm install
npm run dev -- --host 127.0.0.1 --port 5174
```

## Build

```bash
fnm use 24
npm run build
```

## API

The default API base is:

```text
http://127.0.0.1:8010/demo/editor/api/
```

For local development, override it with `VITE_DCAI_API_BASE_URL`. A backend root URL such as `http://127.0.0.1:8010` is also accepted; the frontend will append `/api/`.

The editor currently supports the core field types `Str`, `Num`, and `Ctn`, with Choice, unit, multiplicity, file, and image as field properties.
