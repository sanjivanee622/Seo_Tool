# Product SEO Studio (Local)

A beginner-friendly local application that reads PDF product catalogues and asks a local Ollama model to generate structured SEO content.

## What it does
- Reads selectable text from uploaded PDF catalogues.
- Sends the extracted text to Ollama running on your computer.
- Uses editable SEO instructions, including technical accuracy and Yoast-style readability requirements.
- Produces SEO fields, HTML descriptions, a specification table, image guidance, and a "Please check" list.
- Lets you download JSON and HTML output.

## Requirements
- Windows 10/11
- Python 3.10 or newer
- Ollama installed and running
- At least 8 GB RAM recommended for the small model; 16 GB is more comfortable.

## Installation (Windows)

### 1. Install Python
Download Python from https://www.python.org/downloads/
During installation, tick **Add Python to PATH**.

### 2. Install Ollama
Download from https://ollama.com/download

Open PowerShell and run:

```powershell
ollama pull qwen2.5:3b
```

Wait until the download completes. This is a local model; do not choose a model ending in `:cloud` if you want local inference.

Check:

```powershell
ollama list
```

### 3. Set up this project
Extract the ZIP to a folder such as:

`C:\ProductSEOStudio`

Open PowerShell in that folder and run:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation, use this once for the current terminal:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 4. Start the app

```powershell
streamlit run app.py
```

Your browser should open the local app, usually at:

`http://localhost:8501`

If it does not open automatically, copy that address into your browser.

## Daily use
1. Make sure Ollama is running.
2. In PowerShell, open the project folder and activate `.venv`.
3. Run `streamlit run app.py`.
4. Upload one product catalogue PDF.
5. Enter the exact product model.
6. Click **Generate product SEO**.
7. Review the generated output against the catalogue.
8. Download JSON or HTML and paste the approved content into WooCommerce.

## Important notes
- The PDF must contain selectable text. Scanned/image-only PDFs need OCR before use. If extraction is empty, OCR the PDF first.
- The app sends catalogue text only to the local Ollama service at `localhost`; it does not upload it to a cloud AI service.
- Very large PDFs are limited to the first 85,000 extracted characters in this starter version. Split large catalogues by product for better accuracy.
- This is a drafting assistant, not an automatic fact verifier. Always compare technical claims and every specification against the original catalogue before publishing.
- The app does not publish to WordPress or connect to Google Drive. It works with local PDF files as requested.
- Never use a cloud model tag (for example, a model ending in `:cloud`) for private local catalogue processing.
