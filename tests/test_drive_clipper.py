import os
import unittest
from pathlib import Path
import importlib.util

ROOT=Path(__file__).resolve().parents[1]
os.environ.setdefault("DASHBOARD_URL","https://example.invalid")
os.environ.setdefault("DASHBOARD_TOKEN","test-token")
os.environ.setdefault("GOOGLE_CLIENT_ID","test-client")
os.environ.setdefault("GOOGLE_CLIENT_SECRET","test-secret")
os.environ.setdefault("GOOGLE_PRIMARY_REFRESH_TOKEN","test-refresh")
os.environ.setdefault("GOOGLE_PRIMARY_OUTPUT_FOLDER_ID","test-folder")
spec=importlib.util.spec_from_file_location("drive_clipper",ROOT/"scripts/process_drive_job.py")
clipper=importlib.util.module_from_spec(spec)
spec.loader.exec_module(clipper)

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
    def test_candidate_windows_are_short_and_non_overlapping(self):
        peaks=[5,18,39,90,140,190,240,290,340,390,440,490]
        scenes=[11,44,95,145,195,245,295,345,395,445,495]
        picks=clipper.candidates(600,peaks,scenes,[])
        self.assertLessEqual(len(picks),5)
        for score,start,end,transcript in picks:
            self.assertGreaterEqual(end-start,18)
            self.assertLessEqual(end-start,38.01)
        ordered=sorted(picks,key=lambda x:x[1])
        for left,right in zip(ordered,ordered[1:]):
            self.assertLessEqual(left[2],right[1])

if __name__=="__main__":
    unittest.main()
