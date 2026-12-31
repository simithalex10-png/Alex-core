import unittest
from pathlib import Path
from unittest.mock import patch

import knowledge_core
import servidor

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def fixture_bytes(name):
    return (FIXTURES / name).read_bytes()


class KnowledgeExtractionTests(unittest.TestCase):
    def assert_extracted_token(self, file_name, mime_type, token):
        result = knowledge_core.extract_document(file_name, mime_type, fixture_bytes(file_name))
        self.assertEqual(result["status"], "extracted", result)
        self.assertIn(token, result["text"])
        self.assertNotEqual(result["text"].strip(), file_name)
        return result

    def test_txt_csv_pdf_office_and_zip_extract_real_fixture_text(self):
        self.assert_extracted_token("notes.txt", "text/plain", "TXTZX91")
        self.assert_extracted_token("sheet.csv", "text/csv", "CSVZX91")
        self.assert_extracted_token("sample.pdf", "application/pdf", "PDFZX91")
        self.assert_extracted_token(
            "sample.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "DOCXZX91",
        )
        self.assert_extracted_token(
            "sample.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "XLSXZX91",
        )
        self.assert_extracted_token(
            "sample.pptx",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "PPTXZX91",
        )
        self.assert_extracted_token("bundle.zip", "application/zip", "ZIPZX91")

    def test_image_ocr_reads_real_pixels_and_blank_image_invents_nothing(self):
        if not knowledge_core.tesseract_available():
            missing = knowledge_core.extract_document("sample.png", "image/png", fixture_bytes("sample.png"))
            self.assertEqual(missing["status"], "ocr_unavailable")
            self.assertEqual(missing["text"], "")
            self.assertNotIn("sample.png", missing["text"])
            return
        extracted = self.assert_extracted_token("sample.png", "image/png", "ALEXCOREIMGZX91")
        self.assertIn("Tesseract", extracted["detail"])
        blank = knowledge_core.extract_document("blank.png", "image/png", fixture_bytes("blank.png"))
        self.assertEqual(blank["text"], "")
        self.assertIn(blank["status"], ("empty", "failed"))
        self.assertNotIn("blank.png", blank["text"])

    def test_corrupt_or_legacy_files_do_not_invent_document_text(self):
        fake_pdf = knowledge_core.extract_document("contrato.pdf", "application/pdf", b"%PDF-1.4\n%not-a-real-pdf")
        self.assertEqual(fake_pdf["text"], "")
        self.assertNotIn("contrato", fake_pdf["text"].lower())
        legacy = knowledge_core.extract_document("legado.doc", "application/msword", b"\xd0\xcf\x11\xe0fake-ole")
        self.assertEqual(legacy["status"], "unsupported")
        self.assertEqual(legacy["text"], "")
        empty_docx = knowledge_core.extract_document(
            "vazio.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            b"PK\x03\x04not-a-docx",
        )
        self.assertEqual(empty_docx["text"], "")
        self.assertIn(empty_docx["status"], ("failed", "empty"))

    def test_search_ranks_extracted_content_and_titles(self):
        pdf = knowledge_core.extract_document("sample.pdf", "application/pdf", fixture_bytes("sample.pdf"))
        csv_doc = knowledge_core.extract_document("sheet.csv", "text/csv", fixture_bytes("sheet.csv"))
        rows = [
            {"title": "sample.pdf", "content": pdf["text"]},
            {"title": "sheet.csv", "content": csv_doc["text"]},
            {"title": "arte", "content": "desenho e ilustracao"},
        ]
        ranked = knowledge_core.rank_documents("PDFZX91", rows)
        self.assertEqual(ranked[0]["title"], "sample.pdf")
        ranked_csv = knowledge_core.rank_documents("estoque qualidade", rows)
        self.assertEqual(ranked_csv[0]["title"], "sheet.csv")

    def test_conflict_detection_uses_extracted_claims_and_skips_empty_text(self):
        conflicts = knowledge_core.detect_document_conflicts([
            {"id": "a", "title": "Politica de prazo", "text": "O prazo de atendimento é 10 dias.", "version": 1},
            {"id": "b", "title": "Politica revisada", "text": "O prazo de atendimento é 30 dias.", "version": 1},
            {"id": "c", "title": "Imagem sem texto", "text": "", "version": 1},
        ])
        kinds = {item["kind"] for item in conflicts}
        self.assertIn("numeric_claim", kinds)
        self.assertTrue(any("prazo" in item["summary"] for item in conflicts))
        self.assertFalse(any(item["document_a"] == "c" or item["document_b"] == "c" for item in conflicts))
        same_title = knowledge_core.detect_document_conflicts([
            {"id": "d", "title": "POP Expedição", "text": "Separar o pedido na doca 1.", "version": 1},
            {"id": "e", "title": "POP Expedição", "text": "Separar o pedido na doca 4.", "version": 2},
        ])
        self.assertTrue(any(item["kind"] == "same_title" for item in same_title))
        identical = knowledge_core.detect_document_conflicts([
            {"id": "f", "title": "Copia A", "text": "Texto igual ZXCONF", "version": 1},
            {"id": "g", "title": "Copia B", "text": "Texto igual ZXCONF", "version": 1},
        ])
        self.assertEqual(identical, [])
        self.assertEqual(knowledge_core.detect_document_conflicts([]), [])
        self.assertEqual(knowledge_core.extract_claims(""), [])

    def test_normalize_still_deduplicates_extracted_text(self):
        text = knowledge_core.extract_document("notes.txt", "text/plain", fixture_bytes("notes.txt"))["text"]
        first = knowledge_core.normalize_document(text)
        second = knowledge_core.normalize_document("  " + text.upper() + "  ")
        self.assertEqual(first["digest"], second["digest"])


class KnowledgeIndexHookTests(unittest.TestCase):
    def test_persist_indexes_only_extracted_text(self):
        raw = fixture_bytes("sample.docx")
        with patch("servidor.db_connect") as connect, patch("servidor.save_knowledge_document") as save_doc:
            cursor = connect.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
            result = servidor.persist_file_extraction("file-1", "sample.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", raw)
        self.assertEqual(result["status"], "extracted")
        self.assertIn("DOCXZX91", result["text"])
        save_doc.assert_called_once()
        self.assertEqual(save_doc.call_args.args[0], "sample.docx")
        self.assertIn("DOCXZX91", save_doc.call_args.args[1])
        self.assertEqual(save_doc.call_args.args[2], "file:file-1")
        update_sql = cursor.execute.call_args_list[0].args[0]
        self.assertIn("extracted_text", update_sql)

    def test_persist_does_not_index_when_extraction_is_empty(self):
        with patch("servidor.db_connect") as connect, patch("servidor.save_knowledge_document") as save_doc:
            connect.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
            result = servidor.persist_file_extraction("file-2", "legado.doc", "application/msword", b"OLE-not-extracted")
        self.assertEqual(result["text"], "")
        save_doc.assert_not_called()
