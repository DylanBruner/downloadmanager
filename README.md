# Web-based Download Manager

A simple, modern web-based download manager built with Python 3 and Flask.

## Features

- 🚀 Add downloads via URL
- 📊 Real-time download progress tracking
- ⚡ Download speed monitoring
- ❌ Cancel active downloads
- 📁 Automatic file management
- 🎨 Modern, responsive web interface

## Installation

1. **Install Python 3** (if not already installed)
   ```bash
   python3 --version
   ```

2. **Install dependencies**
   ```bash
   pip3 install -r requirements.txt
   ```

## Usage

1. **Start the server**
   ```bash
   python3 app.py
   ```

2. **Open your browser**
   Navigate to `http://localhost:5000`

3. **Add downloads**
   - Enter a download URL in the input field
   - Click "Add Download" or press Enter
   - Watch the progress in real-time

## How it Works

- Downloads are stored in the `downloads/` folder
- The web interface updates every second to show progress
- You can cancel active downloads or remove completed ones
- Completed downloads can be accessed via the "Download" button

## Requirements

- Python 3.6+
- Flask 3.0.0
- requests 2.31.0

## Notes

- The download manager supports multiple concurrent downloads
- Files are automatically saved with their original names (or generated names if unavailable)
- If a file with the same name exists, a counter is appended (e.g., `file_1.zip`)

