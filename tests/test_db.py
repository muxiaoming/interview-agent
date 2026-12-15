from interview_agent import db


def test_six_tables_and_recording_links(tmp_path):
    path = tmp_path / "interviews.db"
    with db.connect(path) as conn:
        db.init_db(conn)
        db.upsert_interview(
            conn,
            {
                "id": "i1",
                "created_at": "2026-12-11T16:03:26+08:00",
                "company": "Acme",
                "role": "Backend",
                "round": "一面",
                "status": "recorded",
                "consent": 1,
                "duration_sec": 12.5,
                "source_dir": "raw/i1",
            },
        )
        db.replace_recordings(
            conn,
            "i1",
            [
                {
                    "id": "i1.system.000",
                    "interview_id": "i1",
                    "kind": "system",
                    "role": "interviewer",
                    "path": "raw/i1.system.000.wav",
                    "duration_sec": 12.5,
                    "rms_dbfs": -20.0,
                    "sample_rate": 48000,
                    "channels": 1,
                    "derived": 0,
                }
            ],
        )
        assert db.counts(conn)["interviews"] == 1
        assert db.counts(conn)["recordings"] == 1
        assert db.list_interviews(conn)[0]["recording_count"] == 1
        db.update_interview_meta(conn, "i1", "New", "Role", "二面")
        assert db.list_interviews(conn)[0]["company"] == "New"


def test_verify_reports_missing_file(tmp_path):
    path = tmp_path / "interviews.db"
    with db.connect(path) as conn:
        db.init_db(conn)
        db.upsert_interview(
            conn,
            {
                "id": "i1",
                "created_at": "2026-12-11T16:03:26+08:00",
                "company": "",
                "role": "",
                "round": "",
                "status": "recorded",
                "consent": 0,
                "duration_sec": 0,
                "source_dir": "",
            },
        )
        db.replace_recordings(
            conn,
            "i1",
            [
                {
                    "id": "i1.system.000",
                    "interview_id": "i1",
                    "kind": "system",
                    "role": "interviewer",
                    "path": "not-there.wav",
                    "duration_sec": 0,
                    "rms_dbfs": -120,
                    "sample_rate": 0,
                    "channels": 0,
                    "derived": 0,
                }
            ],
        )
        report = db.verify(conn, tmp_path)
        assert len(report["missing_files"]) == 1
        assert report["orphan_recordings"] == 0
