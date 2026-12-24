"""Synthetic document/media extraction checks; no real people's recordings."""
import io, unittest, tempfile, subprocess, shutil
from pathlib import Path
from app.media import extract, video_frames
class MediaTests(unittest.TestCase):
 def test_pdf(self):
    from pypdf import PdfWriter
    w=PdfWriter()
    w.add_blank_page(width=200,height=200)
    buf=io.BytesIO()
    w.write(buf)
    text,kind=extract('test.pdf',buf.getvalue())
    self.assertEqual(kind,'pdf_text')
 def test_docx(self):
    from docx import Document
    d=Document()
    d.add_paragraph('Synthetic document text')
    buf=io.BytesIO()
    d.save(buf)
    text,kind=extract('test.docx',buf.getvalue())
    self.assertIn('Synthetic document text',text)
    self.assertEqual(kind,'docx_text')
 @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'Media CLI unavailable')
 def test_sample_frames(self):
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'sample.mp4'
        subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-f','lavfi','-i','color=c=blue:s=320x180:r=10','-t','2','-pix_fmt','yuv420p','-c:v','mpeg4',str(path)],check=True)
        data=path.read_bytes()
        meta,kind=extract('sample.mp4',data)
        self.assertEqual(kind,'media_metadata')
        self.assertIn('video',meta)
        frames=video_frames('sample.mp4',data)
        self.assertEqual(len(frames),3)
        self.assertTrue(all(len(f['jpeg_base64'])>100 for f in frames))
