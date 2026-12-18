"""Unit tests for parser.py."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from szu_charts.parser import ParseError, parse_szu_pdf

SYNTHETIC_XHTML = """<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml">
  <body>
    <page>
      <!-- Season headers -->
      <word xMin="150" yMin="50" xMax="220" yMax="62">2024/2025</word>
      <word xMin="450" yMin="50" xMax="520" yMax="62">2025/2026</word>

      <!-- Week headers (at least 10 tokens with yMin=70 and season yMin=50 so distance is 20 -> fails abs(cluster_y - s.y_min) <= 10.0!) -->
      <!-- Let's put seasons at yMin=60 and week headers at yMin=68 -->
      <word xMin="150" yMin="60" xMax="220" yMax="72">2024/2025</word>
      <word xMin="450" yMin="60" xMax="520" yMax="72">2025/2026</word>

      <word xMin="100" yMin="68" xMax="130" yMax="80">40.</word>
      <word xMin="135" yMin="68" xMax="165" yMax="80">41.</word>
      <word xMin="170" yMin="68" xMax="200" yMax="80">42.</word>
      <word xMin="205" yMin="68" xMax="235" yMax="80">43.</word>
      <word xMin="240" yMin="68" xMax="270" yMax="80">44.</word>
      <word xMin="400" yMin="68" xMax="430" yMax="80">40.</word>
      <word xMin="435" yMin="68" xMax="465" yMax="80">41.</word>
      <word xMin="470" yMin="68" xMax="500" yMax="80">42.</word>
      <word xMin="505" yMin="68" xMax="535" yMax="80">43.</word>
      <word xMin="540" yMin="68" xMax="570" yMax="80">44.</word>

      <!-- Row labels -->
      <word xMin="10" yMin="100" xMax="40" yMax="112">A</word>
      <word xMin="10" yMin="120" xMax="90" yMax="132">A H 1 pdm</word>
      <word xMin="10" yMin="140" xMax="60" yMax="152">A H 3</word>
      <word xMin="10" yMin="160" xMax="40" yMax="172">B</word>
      <word xMin="10" yMin="180" xMax="60" yMax="192">RSV</word>
      <word xMin="10" yMin="200" xMax="60" yMax="212">SM</word>
      <word xMin="10" yMin="220" xMax="75" yMax="232">Celkem:</word>
      <!-- Right-hand Kumulativně column that should be excluded -->
      <word xMin="700" yMin="100" xMax="760" yMax="112">##########</word>

      <!-- Values for 2024/2025 (5 weeks: 40, 41, 42, 43, 44) -->
      <word xMin="105" yMin="100" xMax="125" yMax="112">5</word>
      <word xMin="140" yMin="100" xMax="160" yMax="112">8</word>
      <word xMin="175" yMin="100" xMax="195" yMax="112">1</word>
      <word xMin="210" yMin="100" xMax="230" yMax="112">1</word>
      <word xMin="245" yMin="100" xMax="265" yMax="112">1</word>

      <word xMin="105" yMin="120" xMax="125" yMax="132">2</word>
      <word xMin="140" yMin="120" xMax="160" yMax="132">3</word>
      <word xMin="175" yMin="120" xMax="195" yMax="132">1</word>
      <word xMin="210" yMin="120" xMax="230" yMax="132">1</word>
      <word xMin="245" yMin="120" xMax="265" yMax="132">1</word>

      <word xMin="105" yMin="140" xMax="125" yMax="152">1</word>
      <word xMin="140" yMin="140" xMax="160" yMax="152">2</word>
      <word xMin="175" yMin="140" xMax="195" yMax="152">1</word>
      <word xMin="210" yMin="140" xMax="230" yMax="152">1</word>
      <word xMin="245" yMin="140" xMax="265" yMax="152">1</word>

      <word xMin="105" yMin="160" xMax="125" yMax="172">0</word>
      <word xMin="140" yMin="160" xMax="160" yMax="172">1</word>
      <word xMin="175" yMin="160" xMax="195" yMax="172">1</word>
      <word xMin="210" yMin="160" xMax="230" yMax="172">1</word>
      <word xMin="245" yMin="160" xMax="265" yMax="172">1</word>

      <word xMin="105" yMin="180" xMax="125" yMax="192">10</word>
      <word xMin="140" yMin="180" xMax="160" yMax="192">15</word>
      <word xMin="175" yMin="180" xMax="195" yMax="192">1</word>
      <word xMin="210" yMin="180" xMax="230" yMax="192">1</word>
      <word xMin="245" yMin="180" xMax="265" yMax="192">1</word>

      <word xMin="105" yMin="200" xMax="125" yMax="212">2</word>
      <word xMin="140" yMin="200" xMax="160" yMax="212">4</word>
      <word xMin="175" yMin="200" xMax="195" yMax="212">1</word>
      <word xMin="210" yMin="200" xMax="230" yMax="212">1</word>
      <word xMin="245" yMin="200" xMax="265" yMax="212">1</word>

      <word xMin="105" yMin="220" xMax="125" yMax="232">100</word>
      <word xMin="140" yMin="220" xMax="160" yMax="232">120</word>
      <word xMin="175" yMin="220" xMax="195" yMax="232">10</word>
      <word xMin="210" yMin="220" xMax="230" yMax="232">10</word>
      <word xMin="245" yMin="220" xMax="265" yMax="232">10</word>

      <!-- Values for 2025/2026 (5 weeks: 40, 41, 42, 43, 44 - week 44 has Celkem 0) -->
      <word xMin="405" yMin="100" xMax="425" yMax="112">12</word>
      <word xMin="440" yMin="100" xMax="460" yMax="112">20</word>
      <word xMin="475" yMin="100" xMax="495" yMax="112">15</word>
      <word xMin="510" yMin="100" xMax="530" yMax="112">2</word>
      <word xMin="545" yMin="100" xMax="565" yMax="112">0</word>

      <word xMin="405" yMin="120" xMax="425" yMax="132">4</word>
      <word xMin="440" yMin="120" xMax="460" yMax="132">6</word>
      <word xMin="475" yMin="120" xMax="495" yMax="132">5</word>
      <word xMin="510" yMin="120" xMax="530" yMax="132">1</word>
      <word xMin="545" yMin="120" xMax="565" yMax="132">0</word>

      <word xMin="405" yMin="140" xMax="425" yMax="152">3</word>
      <word xMin="440" yMin="140" xMax="460" yMax="152">5</word>
      <word xMin="475" yMin="140" xMax="495" yMax="152">4</word>
      <word xMin="510" yMin="140" xMax="530" yMax="152">0</word>
      <word xMin="545" yMin="140" xMax="565" yMax="152">0</word>

      <word xMin="405" yMin="160" xMax="425" yMax="172">1</word>
      <word xMin="440" yMin="160" xMax="460" yMax="172">2</word>
      <word xMin="475" yMin="160" xMax="495" yMax="172">3</word>
      <word xMin="510" yMin="160" xMax="530" yMax="172">1</word>
      <word xMin="545" yMin="160" xMax="565" yMax="172">0</word>

      <word xMin="405" yMin="180" xMax="425" yMax="192">25</word>
      <word xMin="440" yMin="180" xMax="460" yMax="192">30</word>
      <word xMin="475" yMin="180" xMax="495" yMax="192">25</word>
      <word xMin="510" yMin="180" xMax="530" yMax="192">8</word>
      <word xMin="545" yMin="180" xMax="565" yMax="192">0</word>

      <word xMin="405" yMin="200" xMax="425" yMax="212">5</word>
      <word xMin="440" yMin="200" xMax="460" yMax="212">7</word>
      <word xMin="475" yMin="200" xMax="495" yMax="212">6</word>
      <word xMin="510" yMin="200" xMax="530" yMax="212">2</word>
      <word xMin="545" yMin="200" xMax="565" yMax="212">0</word>

      <word xMin="405" yMin="220" xMax="425" yMax="232">150</word>
      <word xMin="440" yMin="220" xMax="460" yMax="232">200</word>
      <word xMin="475" yMin="220" xMax="495" yMax="232">150</word>
      <word xMin="510" yMin="220" xMax="530" yMax="232">80</word>
      <word xMin="545" yMin="220" xMax="565" yMax="232">0</word>
    </page>
  </body>
</html>
"""


class TestParser(unittest.TestCase):
    """Test suite for SZU PDF parsing."""

    def test_parse_szu_pdf_success(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / "test_report.pdf"
            pdf_path.write_bytes(b"%PDF-1.4 synthetic")

            with patch(
                "szu_charts.parser._run_pdftotext_bbox", return_value=SYNTHETIC_XHTML
            ):
                report = parse_szu_pdf(pdf_path)

            self.assertEqual(report.source_name, "test_report.pdf")
            self.assertEqual(len(report.seasons), 2)

            s1 = report.seasons[0]
            self.assertEqual(s1.name, "2024/2025")
            self.assertEqual(s1.weeks, [40, 41, 42, 43, 44])
            self.assertEqual(s1.rows["A H1 pdm"], [2, 3, 1, 1, 1])
            self.assertEqual(s1.rows["A H3"], [1, 2, 1, 1, 1])

            s2 = report.seasons[1]
            self.assertEqual(s2.name, "2025/2026")
            self.assertEqual(
                s2.weeks, [40, 41, 42, 43]
            )  # Week 44 filtered out because Celkem is 0
            self.assertEqual(s2.rows["A H1 pdm"], [4, 6, 5, 1])

    def test_parse_szu_pdf_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            missing_path = Path(tmpdir) / "nonexistent.pdf"
            with self.assertRaises(ParseError):
                parse_szu_pdf(missing_path)

    def test_parse_szu_pdf_missing_header(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / "bad.pdf"
            pdf_path.write_bytes(b"%PDF-1.4 bad")
            bad_xhtml = '<html><body><page><word xMin="10" yMin="10" xMax="20" yMax="20">NoHeader</word></page></body></html>'
            with (
                patch("szu_charts.parser._run_pdftotext_bbox", return_value=bad_xhtml),
                self.assertRaises(ParseError),
            ):
                parse_szu_pdf(pdf_path)


if __name__ == "__main__":
    unittest.main()
