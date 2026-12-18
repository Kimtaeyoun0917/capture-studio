from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from icons import get_icon

BASE_CSS = """
<style>
  body {
    font-family: '맑은 고딕', 'Malgun Gothic', sans-serif;
    color: #1E293B;
    font-size: 13px;
    line-height: 1.65;
    margin: 0;
    padding: 6px 10px 16px 10px;
  }
  h1 {
    font-size: 20px;
    color: #0F172A;
    margin: 0 0 10px 0;
    padding-bottom: 8px;
    border-bottom: 2px solid #2563EB;
  }
  h2 {
    font-size: 15px;
    color: #1D4ED8;
    margin: 18px 0 8px 0;
  }
  p { margin: 6px 0; }
  ul, ol { margin: 6px 0 10px 18px; padding: 0; }
  li { margin: 5px 0; }
  .card {
    background-color: #F8FAFC;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 12px 14px;
    margin: 10px 0;
  }
  .tip {
    background-color: #EFF6FF;
    border-left: 4px solid #2563EB;
    padding: 10px 12px;
    margin: 10px 0;
    color: #1E3A8A;
  }
  .purple {
    background-color: #F5F3FF;
    border-left: 4px solid #7C3AED;
    padding: 10px 12px;
    margin: 10px 0;
    color: #4C1D95;
  }
  .green {
    background-color: #ECFDF5;
    border-left: 4px solid #059669;
    padding: 10px 12px;
    margin: 10px 0;
    color: #065F46;
  }
  .key {
    background-color: #E2E8F0;
    color: #0F172A;
    border: 1px solid #94A3B8;
    padding: 1px 6px;
    font-weight: bold;
    font-size: 12px;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    margin: 10px 0;
    font-size: 12.5px;
  }
  th {
    background-color: #EFF6FF;
    color: #1E3A8A;
    text-align: left;
    padding: 8px 10px;
    border: 1px solid #BFDBFE;
  }
  td {
    padding: 7px 10px;
    border: 1px solid #E2E8F0;
    vertical-align: top;
  }
  tr:nth-child(even) td { background-color: #F8FAFC; }
</style>
"""

MANUAL_SECTIONS = [
    (
        "🚀  30초 시작하기",
        BASE_CSS
        + """
        <h1>🚀 Capture Studio 30초 시작하기</h1>
        <p><b>Capture Studio</b>는 화면 캡처부터 편집, AI 배경 제거(누끼), 이미지 속 글자 추출(OCR)까지 인터넷 없이 PC에서 바로 끝내는 올인원 캡처 도구입니다.</p>

        <div class="card">
          <h2>딱 3단계로 끝내는 기본 사용법</h2>
          <ol>
            <li><b>캡처 시작</b>: 실행창의 <b>[직접지정]</b> 버튼을 누르거나, 어느 화면에서나 <span class="key">Ctrl + Shift + 1</span> 을 누르세요.</li>
            <li><b>영역 드래그</b>: 원하는 부분을 마우스로 드래그한 뒤 <b>왼쪽 버튼을 떼면</b> 즉시 편집창이 열립니다. (동시에 자동 저장 &amp; 클립보드 복사 완료!)</li>
            <li><b>편집 후 붙여넣기</b>: 화살표·사각형·텍스트·모자이크로 꾸민 뒤 상단 <b>[복사]</b> (<span class="key">Ctrl + C</span>)를 눌러 문서나 메신저에 <span class="key">Ctrl + V</span> 로 바로 붙여넣으세요.</li>
          </ol>
        </div>

        <div class="green">
          <b>💡 창을 닫아도 꺼지지 않아요 (트레이 상주)</b><br/>
          실행창이나 편집창의 <b>X(닫기)</b> 버튼을 눌러도 프로그램이 완전히 종료되지 않고, 윈도우 우측 하단 <b>작업 표시줄 트레이(시계 옆 ▲)</b>에서 대기합니다.<br/>
          언제든 <span class="key">Ctrl + Shift + 1</span> 만 누르면 바로 캡처할 수 있습니다. 완전히 끄려면 트레이 아이콘 우클릭 → <b>[완전 종료]</b>를 선택하세요.
        </div>

        <div class="tip">
          <b>💡 편집창은 항상 깔끔하게 1개만 유지됩니다</b><br/>
          새로 캡처할 때마다 편집창이 여러 개 쌓이지 않고, 이전 캡처는 오른쪽 <b>[최근 캡처]</b> 목록에 자동 저장되면서 새 화면으로 바로 전환됩니다.
        </div>
        """,
    ),
    (
        "📸  화면 캡처 방법",
        BASE_CSS
        + """
        <h1>📸 4가지 화면 캡처 방법 &amp; 이력 관리</h1>
        <table>
          <tr><th style="width:24%">캡처 방식</th><th style="width:22%">기본 단축키</th><th>언제 쓰면 좋나요?</th></tr>
          <tr>
            <td><b>직접지정</b></td>
            <td><span class="key">Ctrl + Shift + 1</span></td>
            <td>가장 자주 쓰는 방식! 마우스로 사각형을 드래그하고 손을 떼는 즉시 편집창으로 열립니다.</td>
          </tr>
          <tr>
            <td><b>자유형</b></td>
            <td><span class="key">Ctrl + Shift + 2</span></td>
            <td>마우스로 자유롭게 그린 모양 그대로 오려내며, 바깥쪽은 <b>투명 PNG</b>로 저장됩니다.</td>
          </tr>
          <tr>
            <td><b>전체화면</b></td>
            <td>실행창 / 새캡처 ▾</td>
            <td>연결된 모니터 화면 전체를 클릭 한 번으로 고해상도 캡처합니다.</td>
          </tr>
          <tr>
            <td><b>크기지정</b></td>
            <td>실행창 / 새캡처 ▾</td>
            <td><b>800×600</b> 등 정확한 픽셀 크기나 프리셋을 지정해 위치를 맞춘 뒤 <span class="key">Enter</span> 로 캡처합니다.</td>
          </tr>
        </table>
        <p>※ 캡처 도중 취소하고 싶으면 <span class="key">ESC</span> 키를 누르세요.</p>

        <h2>📂 자동 저장 &amp; 최근 캡처 목록 (최대 999장)</h2>
        <ul>
          <li>캡처 즉시 지정한 폴더(기본: <code>문서\\CaptureStudio\\Captures\\날짜</code>)에 <b>고해상도 무손실 PNG</b>로 자동 저장됩니다.</li>
          <li>편집창 오른쪽 <b>[최근 캡처]</b> 탭에서 최근 100장을 썸네일로 빠르게 볼 수 있고, 검색창에 파일명이나 OCR 글자를 입력하면 폴더 전체를 검색합니다.</li>
          <li>하단 <b>[폴더]</b> 버튼으로 저장 폴더를 바로 열거나, <b>[모두저장]</b>으로 여러 장을 PNG/JPG/WEBP로 일괄 변환할 수 있습니다.</li>
        </ul>
        """,
    ),
    (
        "🎨  이미지 편집 · 텍스트",
        BASE_CSS
        + """
        <h1>🎨 이미지 편집 &amp; 텍스트 꾸미기</h1>

        <h2>1. 도형 · 펜 · 형광펜 · 모자이크 · 자르기</h2>
        <table>
          <tr><th style="width:22%">도구</th><th>핵심 사용 팁</th></tr>
          <tr><td><b>사각형 · 원형 · 화살표</b></td><td><span class="key">Shift</span> 를 누른 채 드래그하면 <b>정사각형 · 정원 · 곧은 직선</b>으로 그려집니다.<br/>상단 <b>[도형 채우기]</b> 체크 시 내부 색상과 불투명도(10~100%)를 조절할 수 있습니다.</td></tr>
          <tr><td><b>펜 · 형광펜</b></td><td><span class="key">Shift</span> 를 누르면 직선으로 그어집니다. 형광펜은 글자가 가려지지 않도록 투명도를 15~80%로 조절할 수 있습니다.</td></tr>
          <tr><td><b>지우개 · 선택</b></td><td><b>지우개</b>로 문지르거나 <b>선택</b> 도구(또는 객체 우클릭)로 이미 그린 도형·선·텍스트만 골라 <b>이동 · 크기 조절 · 개별 삭제</b>(<span class="key">Delete</span>)할 수 있습니다.</td></tr>
          <tr><td><b>모자이크 · 블러</b></td><td>개인정보·얼굴 등을 드래그해 안전하게 가립니다. 저장 시 픽셀 자체가 변환되어 원본이 남지 않습니다.</td></tr>
          <tr><td><b>자르기</b></td><td>자유 / 1:1 / 4:3 / 16:9 비율로 드래그한 뒤 <b>[자르기 적용]</b> (또는 <span class="key">Enter</span>)을 누르면 잘린 이미지가 즉시 클립보드에 복사되고 최근 목록에도 추가됩니다.</td></tr>
        </table>

        <div class="tip">
          <b>💡 마우스 휠 단축 조작 (정말 편해요!)</b><br/>
          • <span class="key">Alt + 마우스 휠</span> : 현재 도구의 <b>굵기 / 브러시 크기 / 모자이크 강도</b>를 1~50px 사이에서 즉시 조절 (<span class="key">Shift+Alt+휠</span>은 2씩 빠르게 변경)<br/>
          • <span class="key">Ctrl + 마우스 휠</span> : 편집 화면 <b>확대 / 축소</b>
        </div>

        <h2>2. 텍스트 입력 &amp; 꾸미기</h2>
        <ul>
          <li><b>[텍스트]</b> 선택 후 원하는 위치를 클릭하면 팝업 없이 바로 그 자리에 글자를 입력할 수 있습니다.</li>
          <li>위쪽 옵션바에서 <b>글꼴 · 크기 · 굵게/기울임/밑줄 · 가로 정렬(좌/중/우) · 세로 정렬(상/세로중/하) · 글자색 · 배경색 · 테두리색 및 선 굵기</b>를 자유롭게 설정합니다.</li>
          <li><span class="key">Ctrl + Enter</span> 또는 <b>[✓ 완료]</b>(바깥 클릭)로 확정하며, 확정 후에도 <b>더블클릭</b>하면 언제든 다시 수정할 수 있습니다.</li>
        </ul>

        <h2>3. 다른 사진 붙여넣기 (합성)</h2>
        <p>윈도우 탐색기에서 이미지 파일을 편집 화면으로 <b>드래그해서 놓거나</b>, 클립보드에 복사한 사진을 <span class="key">Ctrl + V</span> (또는 상단 <b>[사진붙이기]</b>)로 현재 캡처 위에 자유롭게 올려 배치할 수 있습니다.</p>
        """,
    ),
    (
        "✨  AI·누끼 · OCR",
        BASE_CSS
        + """
        <h1>✨ 통합 [AI·누끼 ▾] 도구 (100% 오프라인)</h1>
        <p>모든 AI 배경 제거와 OCR은 <b>내 PC에서 100% 오프라인으로 실행</b>되며, 이미지가 외부 서버로 전송되지 않아 개인정보가 안전합니다.</p>

        <div class="purple">
          <h2>1. 스마트 객체 누끼 — 클릭 한 번으로 테두리 자동 인식! (<span class="key">K</span>)</h2>
          <ol>
            <li>상단 <b>[AI·누끼 ▾] → [✨ 스마트 객체 누끼]</b> (또는 단축키 <span class="key">K</span>)를 누릅니다.</li>
            <li>따고 싶은 <b>인물이나 물건 위를 좌클릭(또는 살짝 드래그)</b>하면 AI가 테두리를 자동 감지해 <b>초록색 윤곽선</b>으로 표시합니다.</li>
            <li>덜 잡힌 부분은 <b>좌클릭/드래그로 추가</b>하고, 빼고 싶은 배경은 <b>우클릭/드래그로 제외</b>할 수 있습니다.</li>
            <li>마음에 들면 <b>[✂️ 배경 제거 (Enter)]</b> 버튼을 눌러 배경이 투명한 PNG로 완성합니다!</li>
          </ol>
        </div>

        <h2>2. 반대로 배경 살리기 &amp; 미세 보정 브러시</h2>
        <ul>
          <li><b>🔄 반전 (배경 살리기)</b>: 선택한 인물/물건만 지우고 <b>배경을 다시 살아나게</b> 뒤집습니다. 누끼를 이미 딴 뒤에도 클릭 한 번으로 배경↔객체를 바꿀 수 있습니다.</li>
          <li><b>↩ 배경 전체 복원</b>: 배경 제거 전 원본으로 한 번에 되돌립니다.</li>
          <li><b>➖ 누끼 더 제거 / ➕ 누끼 더 추가</b>: 브러시로 문질러 남긴 부분을 더 지우거나, 잘린 부분을 원본에서 다시 살려냅니다. (<span class="key">Alt + 휠</span>로 브러시 크기 즉시 조절!)</li>
          <li>그 외 <b>AI 전체 자동 배경제거(원클릭) · 자유형 누끼 · 사각형 선택 누끼 · 클릭 배경색 제거</b>도 목적에 맞게 고를 수 있습니다.</li>
        </ul>

        <h2>3. 영역 OCR (글자 추출) &amp; AI 얼굴 모자이크</h2>
        <ul>
          <li><b>🔍 영역 OCR (<span class="key">X</span>)</b>: 이미지에서 글자를 뽑고 싶은 영역만 마우스로 드래그하면 한글·영문 텍스트를 인식해 오른쪽 <b>[OCR]</b> 패널에 표시합니다. 직접 수정·복사·TXT 저장이 가능합니다.</li>
          <li><b>👤 AI 얼굴 자동 모자이크</b>: 사진 속 얼굴을 자동으로 찾아 모자이크를 씌워 줍니다.</li>
        </ul>
        """,
    ),
    (
        "⌨️  단축키 · 설정 백업",
        BASE_CSS
        + """
        <h1>⌨️ 단축키 안내 &amp; 설정 저장·백업</h1>

        <h2>기본 단축키 한눈에 보기</h2>
        <table>
          <tr><th style="width:28%">단축키</th><th style="width:28%">기능</th><th>비고</th></tr>
          <tr><td><span class="key">Ctrl + Shift + 1</span></td><td>직접지정 캡처</td><td>어느 창에서나 작동 (전역)</td></tr>
          <tr><td><span class="key">Ctrl + Shift + 2</span></td><td>자유형 투명 PNG 캡처</td><td>어느 창에서나 작동 (전역)</td></tr>
          <tr><td><span class="key">Ctrl + Shift + 3</span></td><td>최근 캡처 / 편집창 열기</td><td>어느 창에서나 작동 (전역)</td></tr>
          <tr><td><span class="key">R</span> / <span class="key">O</span> / <span class="key">A</span></td><td>사각형 / 원형 / 화살표</td><td>Shift와 함께 정형/직선</td></tr>
          <tr><td><span class="key">P</span> / <span class="key">H</span> / <span class="key">T</span> / <span class="key">E</span></td><td>펜 / 형광펜 / 텍스트 / 지우개</td><td>편집창 내 도구 전환</td></tr>
          <tr><td><span class="key">M</span> / <span class="key">B</span> / <span class="key">C</span> / <span class="key">V</span></td><td>모자이크 / 블러 / 자르기 / 선택</td><td>편집창 내 도구 전환</td></tr>
          <tr><td><span class="key">K</span> / <span class="key">X</span></td><td>스마트 누끼 / 영역 OCR</td><td>AI·누끼 빠른 실행</td></tr>
          <tr><td><span class="key">Ctrl + Z</span> / <span class="key">Ctrl + Y</span></td><td>실행 취소 / 다시 실행</td><td>모든 편집·누끼 되돌리기</td></tr>
          <tr><td><span class="key">Ctrl + C</span> / <span class="key">Ctrl + S</span></td><td>이미지 복사 / 파일 저장</td><td>편집 완료 후 바로 공유</td></tr>
          <tr><td><span class="key">Alt + 휠</span> / <span class="key">Ctrl + 휠</span></td><td>굵기 조절 / 화면 확대·축소</td><td>마우스 휠 빠른 조작</td></tr>
          <tr><td><span class="key">F1</span></td><td>초보자 매뉴얼 열기</td><td>언제든 도움말 확인</td></tr>
        </table>

        <div class="green">
          <b>💡 단축키를 내 입맛대로 바꾸는 2가지 방법</b><br/>
          1) 편집창 상단 도구 아이콘(펜, 형광펜, 사각형, AI·누끼 등) 위에서 <b>마우스 오른쪽 클릭</b> → 바로 단축키 변경!<br/>
          2) 상단 <b>[설정]</b> 창에서 모든 전역·도구·동작 단축키를 한 번에 변경하거나 <b>[🔄 단축키 초기화]</b> 할 수 있습니다.
        </div>

        <h2>💾 모든 설정 저장 &amp; 다른 PC로 그대로 옮기기</h2>
        <ul>
          <li>상단 보조 바의 <b>[💾 설정저장]</b> 버튼을 누르면 현재 선 굵기, 투명도, 색상, 도형 채우기, 텍스트 스타일이 모두 저장됩니다.</li>
          <li><b>[설정] → [저장 / 백업 / 초기화]</b> 탭에서 JSON으로 백업/복원하거나, <b>[📦 내 설정 포함 설치 파일(.exe) 만들기]</b>를 누르면 <b>내 단축키와 모든 설정이 담긴 설치 EXE</b>가 만들어져 다른 PC에서도 설치와 동시에 똑같은 환경으로 바로 사용할 수 있습니다.</li>
        </ul>
        """,
    ),
]


class ManualDialog(QDialog):
    """Beginner-friendly interactive visual guide built right into Capture Studio."""

    def __init__(self, parent=None, initial_tab: int = 0):
        super().__init__(parent)
        self.setWindowTitle("Capture Studio - 초보자 사용 매뉴얼")
        self.setWindowIcon(get_icon("help", "#2563EB", 28))
        self.resize(860, 620)
        self.setStyleSheet(
            """
            QDialog { background-color: #F8FAFC; color: #0F172A; }
            QListWidget {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 8px;
                padding: 6px;
                font-family: '맑은 고딕';
                font-size: 13px;
                color: #334155;
                outline: none;
            }
            QListWidget::item {
                padding: 12px 10px;
                margin: 2px 0;
                border-radius: 6px;
            }
            QListWidget::item:hover { background-color: #F1F5F9; color: #0F172A; }
            QListWidget::item:selected {
                background-color: #EFF6FF;
                color: #1D4ED8;
                font-weight: bold;
                border: 1px solid #93C5FD;
            }
            QTextBrowser {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 8px;
                padding: 12px 16px;
            }
            QPushButton {
                background-color: #2563EB;
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                padding: 7px 18px;
                font-family: '맑은 고딕';
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #1D4ED8; }
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 12)
        root.setSpacing(10)

        header = QLabel("📖 Capture Studio 초보자 가이드 — 왼쪽 목차를 눌러 원하는 기능을 쉽게 확인하세요.")
        header.setStyleSheet("color: #1E3A8A; font-family: '맑은 고딕'; font-size: 13px; font-weight: bold; padding: 2px 4px;")
        root.addWidget(header)

        body = QHBoxLayout()
        body.setSpacing(12)

        self.nav = QListWidget()
        self.nav.setFixedWidth(196)
        for title, _ in MANUAL_SECTIONS:
            self.nav.addItem(QListWidgetItem(title))
        self.nav.currentRowChanged.connect(self._on_section_changed)
        body.addWidget(self.nav)

        self.viewer = QTextBrowser()
        self.viewer.setOpenExternalLinks(True)
        body.addWidget(self.viewer, 1)
        root.addLayout(body, 1)

        footer = QHBoxLayout()
        hint = QLabel("팁: 편집 화면에서 언제든 F1 키를 누르면 이 매뉴얼이 열립니다.")
        hint.setStyleSheet("color: #64748B; font-family: '맑은 고딕'; font-size: 11px;")
        footer.addWidget(hint)
        footer.addStretch()

        prev_btn = QPushButton("◀ 이전")
        prev_btn.setStyleSheet("background-color: #E2E8F0; color: #1E293B;")
        prev_btn.clicked.connect(lambda: self.nav.setCurrentRow(max(0, self.nav.currentRow() - 1)))
        next_btn = QPushButton("다음 ▶")
        next_btn.setStyleSheet("background-color: #E2E8F0; color: #1E293B;")
        next_btn.clicked.connect(lambda: self.nav.setCurrentRow(min(len(MANUAL_SECTIONS) - 1, self.nav.currentRow() + 1)))
        close_btn = QPushButton("닫기")
        close_btn.clicked.connect(self.accept)

        footer.addWidget(prev_btn)
        footer.addWidget(next_btn)
        footer.addWidget(close_btn)
        root.addLayout(footer)

        self.nav.setCurrentRow(max(0, min(len(MANUAL_SECTIONS) - 1, initial_tab)))

    def _on_section_changed(self, row: int):
        if 0 <= row < len(MANUAL_SECTIONS):
            self.viewer.setHtml(MANUAL_SECTIONS[row][1])
            self.viewer.verticalScrollBar().setValue(0)
