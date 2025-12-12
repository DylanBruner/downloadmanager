#!/usr/bin/env python3
"""
Simple Web-based Download Manager
"""
import os
import threading
import time
from flask import Flask, render_template, request, jsonify, send_from_directory
from urllib.parse import urlparse
import requests
from pathlib import Path

app = Flask(__name__)
app.config['DOWNLOAD_FOLDER'] = 'downloads'
app.config['MAX_CONCURRENT_DOWNLOADS'] = 3

# Ensure download folder exists
os.makedirs(app.config['DOWNLOAD_FOLDER'], exist_ok=True)

# Store active downloads
downloads = {}
download_lock = threading.Lock()

class DownloadManager:
    def __init__(self):
        self.downloads = {}
        self.lock = threading.Lock()
    
    def get_download_folder(self):
        """Get the current download folder"""
        return app.config['DOWNLOAD_FOLDER']
    
    def set_download_folder(self, folder_path):
        """Set the download folder and ensure it exists"""
        try:
            # Normalize the path
            folder_path = os.path.normpath(folder_path)
            # Create directory if it doesn't exist
            os.makedirs(folder_path, exist_ok=True)
            # Update config
            app.config['DOWNLOAD_FOLDER'] = folder_path
            return True
        except Exception as e:
            return False
    
    def add_download(self, url, download_id):
        """Add a new download"""
        with self.lock:
            if download_id in self.downloads:
                return False
            
            filename = self._get_filename(url, download_id)
            filepath = os.path.join(app.config['DOWNLOAD_FOLDER'], filename)
            
            self.downloads[download_id] = {
                'id': download_id,
                'url': url,
                'filename': filename,
                'filepath': filepath,
                'status': 'queued',
                'progress': 0,
                'total_size': 0,
                'downloaded': 0,
                'speed': 0,
                'thread': None,
                'start_time': None
            }
            return True
    
    def _get_filename(self, url, download_id):
        """Extract filename from URL or generate one"""
        parsed = urlparse(url)
        filename = os.path.basename(parsed.path)
        
        if not filename or '.' not in filename:
            # Try to get filename from Content-Disposition header
            try:
                response = requests.head(url, allow_redirects=True, timeout=5)
                content_disp = response.headers.get('Content-Disposition', '')
                if 'filename=' in content_disp:
                    filename = content_disp.split('filename=')[1].strip('"\'')
            except:
                pass
        
        if not filename or '.' not in filename:
            filename = f"download_{download_id}"
        
        return filename
    
    def start_download(self, download_id):
        """Start downloading a file"""
        with self.lock:
            if download_id not in self.downloads:
                return False
            
            download = self.downloads[download_id]
            if download['status'] != 'queued':
                return False
            
            download['status'] = 'downloading'
            download['start_time'] = time.time()
            
            thread = threading.Thread(target=self._download_file, args=(download_id,))
            thread.daemon = True
            download['thread'] = thread
            thread.start()
            return True
    
    def _download_file(self, download_id):
        """Download file in background thread"""
        try:
            with self.lock:
                download = self.downloads[download_id]
                url = download['url']
                filepath = download['filepath']
            
            # Handle file path conflicts
            counter = 1
            original_filepath = filepath
            while os.path.exists(filepath):
                name, ext = os.path.splitext(original_filepath)
                filepath = f"{name}_{counter}{ext}"
                counter += 1
            
            with self.lock:
                download['filepath'] = filepath
                download['filename'] = os.path.basename(filepath)
            
            # Create session with better connection handling
            session = requests.Session()
            session.headers.update({
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            })
            
            # Use longer timeout: (connect_timeout, read_timeout)
            response = session.get(url, stream=True, timeout=(30, 300))
            response.raise_for_status()
            
            total_size = int(response.headers.get('content-length', 0))
            
            with self.lock:
                download['total_size'] = total_size
            
            downloaded = 0
            last_update = time.time()
            last_downloaded = 0
            
            try:
                with open(filepath, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                            downloaded += len(chunk)
                            
                            current_time = time.time()
                            if current_time - last_update >= 0.5:  # Update every 0.5 seconds
                                speed = (downloaded - last_downloaded) / (current_time - last_update)
                                progress = (downloaded / total_size * 100) if total_size > 0 else 0
                                
                                with self.lock:
                                    download['downloaded'] = downloaded
                                    download['progress'] = progress
                                    download['speed'] = speed
                                
                                last_update = current_time
                                last_downloaded = downloaded
                
                with self.lock:
                    download['status'] = 'completed'
                    download['progress'] = 100
                    download['speed'] = 0
            except (requests.exceptions.ConnectionError, 
                    requests.exceptions.ChunkedEncodingError) as e:
                # Connection dropped during download
                with self.lock:
                    download['status'] = 'error'
                    download['error'] = f'Connection lost during download: {str(e)}'
        
        except (requests.exceptions.ConnectionError, 
                requests.exceptions.ChunkedEncodingError) as e:
            with self.lock:
                download['status'] = 'error'
                download['error'] = f'Connection error: {str(e)}'
        except requests.exceptions.Timeout as e:
            with self.lock:
                download['status'] = 'error'
                download['error'] = f'Request timeout: {str(e)}'
        except requests.exceptions.RequestException as e:
            with self.lock:
                download['status'] = 'error'
                download['error'] = str(e)
        except Exception as e:
            with self.lock:
                download['status'] = 'error'
                download['error'] = f'Unexpected error: {str(e)}'
    
    def cancel_download(self, download_id):
        """Cancel a download"""
        with self.lock:
            if download_id not in self.downloads:
                return False
            
            download = self.downloads[download_id]
            if download['status'] in ['completed', 'cancelled', 'error']:
                return False
            
            download['status'] = 'cancelled'
            
            # Try to delete partial file
            try:
                if os.path.exists(download['filepath']):
                    os.remove(download['filepath'])
            except:
                pass
            
            return True
    
    def _serialize_download(self, download):
        """Create a JSON-serializable copy of download data"""
        if download is None:
            return None
        serializable = {k: v for k, v in download.items() if k != 'thread'}
        return serializable
    
    def get_download(self, download_id):
        """Get download info"""
        with self.lock:
            download = self.downloads.get(download_id)
            return self._serialize_download(download)
    
    def get_all_downloads(self):
        """Get all downloads"""
        with self.lock:
            return [self._serialize_download(d) for d in self.downloads.values()]
    
    def remove_download(self, download_id):
        """Remove download from list"""
        with self.lock:
            if download_id in self.downloads:
                del self.downloads[download_id]
                return True
            return False

# Global download manager instance
dm = DownloadManager()

@app.route('/')
def index():
    """Main page"""
    return render_template('index.html')

@app.route('/api/downloads', methods=['GET'])
def get_downloads():
    """Get all downloads"""
    return jsonify(dm.get_all_downloads())

@app.route('/api/downloads', methods=['POST'])
def add_download():
    """Add a new download"""
    data = request.json
    url = data.get('url', '').strip()
    
    if not url:
        return jsonify({'error': 'URL is required'}), 400
    
    # Validate URL
    try:
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return jsonify({'error': 'Invalid URL'}), 400
    except:
        return jsonify({'error': 'Invalid URL'}), 400
    
    download_id = str(int(time.time() * 1000))
    
    if not dm.add_download(url, download_id):
        return jsonify({'error': 'Failed to add download'}), 500
    
    # Start download immediately
    dm.start_download(download_id)
    
    return jsonify({'id': download_id, 'message': 'Download added'}), 201

@app.route('/api/downloads/<download_id>', methods=['GET'])
def get_download(download_id):
    """Get specific download info"""
    download = dm.get_download(download_id)
    if not download:
        return jsonify({'error': 'Download not found'}), 404
    return jsonify(download)

@app.route('/api/downloads/<download_id>', methods=['DELETE'])
def cancel_download(download_id):
    """Cancel a download"""
    if dm.cancel_download(download_id):
        return jsonify({'message': 'Download cancelled'}), 200
    return jsonify({'error': 'Download not found or cannot be cancelled'}), 404

@app.route('/api/downloads/<download_id>/remove', methods=['DELETE'])
def remove_download(download_id):
    """Remove download from list"""
    if dm.remove_download(download_id):
        return jsonify({'message': 'Download removed'}), 200
    return jsonify({'error': 'Download not found'}), 404

@app.route('/downloads/<filename>')
def download_file(filename):
    """Serve downloaded files"""
    return send_from_directory(app.config['DOWNLOAD_FOLDER'], filename)

@app.route('/api/settings/download-path', methods=['GET'])
def get_download_path():
    """Get current download path"""
    return jsonify({
        'path': app.config['DOWNLOAD_FOLDER'],
        'absolute_path': os.path.abspath(app.config['DOWNLOAD_FOLDER'])
    })

@app.route('/api/settings/download-path', methods=['POST'])
def set_download_path():
    """Set download path"""
    data = request.json
    path = data.get('path', '').strip()
    
    if not path:
        return jsonify({'error': 'Path is required'}), 400
    
    # Validate path
    try:
        # Try to create the directory to validate the path
        os.makedirs(path, exist_ok=True)
        # Check if it's a directory
        if not os.path.isdir(path):
            return jsonify({'error': 'Path is not a valid directory'}), 400
        
        # Update the download folder
        app.config['DOWNLOAD_FOLDER'] = os.path.normpath(path)
        
        return jsonify({
            'message': 'Download path updated',
            'path': app.config['DOWNLOAD_FOLDER'],
            'absolute_path': os.path.abspath(app.config['DOWNLOAD_FOLDER'])
        }), 200
    except Exception as e:
        return jsonify({'error': f'Invalid path: {str(e)}'}), 400

if __name__ == '__main__':
    print("Starting Download Manager...")
    print(f"Download folder: {os.path.abspath(app.config['DOWNLOAD_FOLDER'])}")
    print("Open http://localhost:5000 in your browser")
    app.run(debug=True, host='0.0.0.0', port=4545)

