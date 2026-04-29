import os
import subprocess
import uuid
from flask import Flask, request, send_file, jsonify, render_template
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024 * 1024  # 2GB limit

UPLOAD_FOLDER = 'uploads'
OUTPUT_FOLDER = 'outputs'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/process', methods=['POST'])
def process():
    video_file = request.files.get('video')
    watermark_file = request.files.get('watermark')

    if not video_file or not watermark_file:
        return jsonify({'error': 'Missing video or watermark'}), 400

    # Position/scale data sent from frontend (as % of video dimensions)
    x_pct = float(request.form.get('x_pct', 0))       # 0.0 - 1.0
    y_pct = float(request.form.get('y_pct', 0))       # 0.0 - 1.0
    w_pct = float(request.form.get('w_pct', 0.2))     # watermark width as % of video width
    opacity = float(request.form.get('opacity', 1.0)) # 0.0 - 1.0

    uid = uuid.uuid4().hex
    video_path = os.path.join(UPLOAD_FOLDER, uid + '_' + secure_filename(video_file.filename))
    wm_path = os.path.join(UPLOAD_FOLDER, uid + '_wm_' + secure_filename(watermark_file.filename))
    output_path = os.path.join(OUTPUT_FOLDER, uid + '_output.mp4')

    video_file.save(video_path)
    watermark_file.save(wm_path)

    try:
        # Build ffmpeg overlay filter:
        # - Scale watermark to w_pct% of video width (keep aspect ratio)
        # - Position at x_pct%, y_pct% of video dimensions
        # - Apply opacity via colorchannelmixer alpha
        scale_filter = f"scale=iw*{w_pct}:-1"

        if opacity < 1.0:
            wm_filter = f"[1:v]colorchannelmixer=aa={opacity},{scale_filter}[wm]"
        else:
            wm_filter = f"[1:v]{scale_filter}[wm]"

        overlay_filter = (
            f"{wm_filter};"
            f"[0:v][wm]overlay=x='W*{x_pct}':y='H*{y_pct}'"
        )

        cmd = [
            'ffmpeg', '-y',
            '-i', video_path,
            '-i', wm_path,
            '-filter_complex', overlay_filter,
            '-codec:a', 'copy',
            '-preset', 'fast',
            output_path
        ]

        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.returncode != 0:
            return jsonify({'error': result.stderr}), 500

        return send_file(output_path, as_attachment=True, download_name='watermarked_video.mp4')

    finally:
        # Cleanup uploads (keep output for download)
        if os.path.exists(video_path):
            os.remove(video_path)
        if os.path.exists(wm_path):
            os.remove(wm_path)


if __name__ == '__main__':
    app.run(debug=True, port=5000)
