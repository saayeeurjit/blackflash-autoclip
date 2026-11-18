import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

class PipelineSafetyTests(unittest.TestCase):
    def test_workflow_is_manual_and_scheduled(self):
        p=(ROOT/".github/workflows/authorized-vod-clipping.yml").read_text()
        self.assertIn("workflow_dispatch:",p)
        self.assertIn('cron: "*/15 * * * *"',p)
    def test_pipeline_uses_drive_file_id_not_channel_download(self):
        p=(ROOT/"scripts/process_drive_job.py").read_text()
        self.assertIn("drive/v3/files/",p)
        self.assertNotIn("yt-dlp",p)
        self.assertNotIn("streamlink",p)
    def test_no_auto_publish_or_delete(self):
        p=(ROOT/"scripts/process_drive_job.py").read_text()
        self.assertNotIn("youtube.upload",p)
        self.assertIn("Original source retained",p)
    def test_vertical_qc(self):
        p=(ROOT/"scripts/process_drive_job.py").read_text()
        self.assertIn("(1080,1920)",p)
        self.assertIn("QC failed",p)

if __name__=="__main__":
    unittest.main()
