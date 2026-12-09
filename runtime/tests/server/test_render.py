"""Tests for the semantic lesson renderer (render.py) and `los render` CLI."""
import json
from pathlib import Path

import pytest
import yaml

from learning_os import cli, render


def _sample_doc() -> dict:
    return {
        "schema_version": 1,
        "lesson_id": "sample-lesson",
        "archetype": "lesson",
        "lang": "vi",
        "eyebrow": "Hệ điều hành · Bài 1",
        "title": "Bộ nhớ ảo và phân trang",
        "lede": "Hiểu cách hệ điều hành ánh xạ địa chỉ ảo sang địa chỉ vật lý bằng tiếng Việt có dấu.",
        "estimated_minutes": 15,
        "prerequisites": ["Con trỏ trong C"],
        "objectives": [
            {"bloom": "understand", "description": "Giải thích sự khác biệt giữa địa chỉ ảo và địa chỉ vật lý."},
        ],
        "sections": [
            {
                "id": "intro",
                "title": "Vấn đề khởi đầu",
                "blocks": [
                    {"type": "paragraph", "text": "Mỗi tiến trình thấy **không gian địa chỉ** riêng với `0x0000`."},
                    {"type": "definition", "term": "Trang (Page)", "definition": "Khối bộ nhớ ảo kích thước cố định, thường là 4 KiB."},
                    {"type": "callout", "kind": "key_insight", "title": "Cô lập tiến trình", "body": "Hai tiến trình có thể dùng cùng một địa chỉ ảo mà không đụng độ."},
                    {"type": "callout", "kind": "misconception", "title": "RAM lớn thì không cần phân trang", "body": "Phân trang giải quyết cả bảo vệ bộ nhớ và phân mảnh."},
                    {"type": "callout", "kind": "socratic", "title": "Thử suy nghĩ", "body": "Điều gì xảy ra nếu bảng trang nằm hoàn toàn trong CPU?"},
                    {"type": "worked_example", "title": "Tính chỉ số trang", "problem": "Trang 4 KiB, địa chỉ `0x1234`.", "steps": ["Chia cho 4096 để lấy số trang = 1.", "Phần dư = `0x234` là offset."], "takeaway": "Chỉ số trang + offset xác định duy nhất một byte."},
                    {"type": "comparison", "columns": [
                        {"title": "Địa chỉ ảo", "points": ["Riêng cho từng tiến trình", "Bắt đầu từ 0"]},
                        {"title": "Địa chỉ vật lý", "points": ["Gắn với thanh RAM thật", "Quản lý bởi kernel"]},
                    ]},
                    {"type": "code", "language": "c", "caption": "Ví dụ", "code": "int x = 42;\nprintf(\"%p\\n\", &x);"},
                    {"type": "math", "expression": "physical = frame × 4096 + offset", "caption": "Ánh xạ cơ bản"},
                    {"type": "steps", "items": ["Tách VPN từ địa chỉ ảo", "Tra bảng trang", "Ghép PFN với offset"]},
                    {"type": "list", "ordered": False, "items": ["Mục 1", "Mục 2"]},
                    {
                        "type": "prediction",
                        "question_id": "p-page",
                        "prompt": "Hai tiến trình đọc cùng địa chỉ 0x1000 có đọc cùng dữ liệu vật lý không?",
                        "choices": [{"id": "yes", "text": "Có"}, {"id": "no", "text": "Không nhất thiết"}],
                    },
                    {
                        "type": "reveal_after",
                        "question_id": "p-page",
                        "blocks": [
                            {
                                "type": "visualization",
                                "title": "Mô phỏng bảng trang",
                                "description": "Sơ đồ minh họa ánh xạ trang ảo sang khung vật lý.",
                                "svg": '<svg viewBox="0 0 200 60" role="img"><rect class="node" x="10" y="10" width="80" height="40"/></svg>',
                                "readout_id": "sim-out",
                                "script": "document.getElementById('sim-out').textContent = 'Frame 3';",
                            },
                            {"type": "explain", "question_id": "x-page", "prompt": "Giải thích kết quả vừa thấy."},
                        ],
                    },
                    {
                        "type": "quiz",
                        "question_id": "q-page",
                        "prompt": "Kích thước trang phổ biến trên x86-64 là bao nhiêu?",
                        "input_type": "multiple_choice",
                        "choices": [{"id": "a", "text": "4 KiB"}, {"id": "b", "text": "1 GiB bắt buộc"}],
                        "hints": 2,
                        "confidence": True,
                    },
                    {"type": "feynman", "question_id": "f-page", "concept_id": "paging", "prompt": "Giải thích phân trang cho người mới."},
                    {"type": "practice", "question_id": "pr-page", "prompt": "Tính địa chỉ vật lý.", "criteria": ["Nêu rõ VPN và offset"]},
                ],
            }
        ],
        "summary": ["Địa chỉ ảo tách biệt tiến trình khỏi phần cứng."],
        "reflection": {"type": "reflection", "prompt": "Bạn còn thấy phần nào khó hiểu?"},
        "sources": [{"title": "OSTEP: Paging", "url": "https://pages.cs.wisc.edu/~remzi/OSTEP/"}],
        "limitations": "Bỏ qua bảng trang nhiều cấp và TLB.",
    }


def test_render_all_blocks_and_vietnamese_utf8():
    doc = render.LessonDocument.model_validate(_sample_doc())
    out = render.render_lesson_html(doc)
    assert '<html lang="vi">' in out
    assert 'data-archetype="lesson"' in out
    assert '<link rel="stylesheet" href="/sdk/lesson.css">' in out
    assert '<script src="/sdk/learning-sdk.js" defer></script>' in out
    assert "Bộ nhớ ảo và phân trang" in out
    assert "los-definition" in out
    assert "los-worked-example" in out
    assert "los-compare" in out
    assert "los-code-block" in out
    assert "los-math" in out
    assert "los-steps" in out
    assert "los-lab" in out
    assert 'data-los="prediction"' in out
    assert 'data-los-reveal-after="p-page" hidden' in out
    assert 'data-los="quiz"' in out
    assert 'data-los="feynman"' in out
    assert 'data-los="practice"' in out
    assert 'data-los="reflection"' in out
    assert "data-los-complete" in out


def test_render_escapes_html_in_prose():
    raw = _sample_doc()
    raw["title"] = '<script>alert(1)</script>'
    raw["sections"][0]["blocks"] = [{"type": "paragraph", "text": 'Test <img src=x onerror="evil()"> & `<b>code</b>`'}]
    doc = render.LessonDocument.model_validate(raw)
    out = render.render_lesson_html(doc)
    assert "<script>alert(1)</script>" not in out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in out
    assert "<img src=x" not in out
    assert "<code>&lt;b&gt;code&lt;/b&gt;</code>" in out


def test_validate_catches_missing_assessment_item_and_bad_reveal(tmp_path: Path):
    raw = _sample_doc()
    path = tmp_path / "lesson.yaml"
    path.write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8")
    _, errs = render.validate_lesson_document(path, {"q-page"})
    assert any("p-page" in e and "assessment.json" in e for e in errs)

    raw["sections"][0]["blocks"] = [
        {"type": "reveal_after", "question_id": "missing-q", "blocks": [{"type": "paragraph", "text": "Hi"}]}
    ]
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    _, errs2 = render.validate_lesson_document(path, None)
    assert any("unknown question_id 'missing-q'" in e for e in errs2)


def test_cli_render_and_check(tmp_path: Path, capsys):
    raw = _sample_doc()
    # Strip activities requiring assessment.json or create matching assessment.json
    lesson_yaml = tmp_path / "lesson.yaml"
    lesson_yaml.write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8")
    assessment = {
        "schema_version": 1,
        "assessments": [
            {
                "id": "a1", "version": 1, "title": "A1", "mode": "checkpoint",
                "items": [
                    {"id": qid, "type": "short_answer", "objective_id": "o1", "prompt": "p", "answer": ["x"]}
                    for qid in ("p-page", "x-page", "q-page", "f-page", "pr-page")
                ],
            }
        ],
    }
    (tmp_path / "assessment.json").write_text(json.dumps(assessment), encoding="utf-8")

    cli.main(["render", str(lesson_yaml)])
    out_html = tmp_path / "lesson.html"
    assert out_html.is_file()
    res = json.loads(capsys.readouterr().out)
    assert res["output"] == str(out_html)

    cli.main(["render", str(lesson_yaml), "--check"])
    res_check = json.loads(capsys.readouterr().out)
    assert res_check["in_sync"] is True

    out_html.write_text("stale", encoding="utf-8")
    with pytest.raises(SystemExit):
        cli.main(["render", str(lesson_yaml), "--check"])
