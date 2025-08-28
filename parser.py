import re
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
import json


class UnitType(Enum):
    """법률 단위 타입"""
    LAW = "법률"
    JO = "조"
    HANG = "항"
    HO = "호"
    MOK = "목"


@dataclass
class LegalUnit:
    """법률 단위 데이터 클래스"""
    unit_type: UnitType
    unit_number: str
    title: Optional[str]
    content: str
    unit_path: str
    full_id: str
    parent_id: Optional[str]
    revision_dates: List[str]
    metadata: Dict


class KoreanLawParser:
    """한국 법규 파싱 클래스"""

    def __init__(self, law_name: str = ""):
        self.law_name = law_name
        self.units: List[LegalUnit] = []
        self.current_jo = None
        self.current_hang = None
        self.current_ho = None

        # 정규식 패턴
        self.patterns = {
            'jo': re.compile(r'제(\d+조(?:의\d+)?)\s*\(([^)]+)\)'),  # 제3조(적용 제외)
            'hang': re.compile(r'([①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮])'),  # ① (줄 시작이 아니어도 OK)
            'ho': re.compile(r'^(\d+)\.\s*(.*)'),  # 1. 내용
            'mok': re.compile(r'^([가나다라마바사아자차카타파하])\.\s*(.*)'),  # 가. 내용
            'revision': re.compile(r'<([^>]+)>'),  # <개정 2016. 1. 19.>
            'law_reference': re.compile(r'「([^」]+)」'),  # 「문화유산의 보존 및 활용에 관한 법률」
        }

    def parse(self, text: str) -> List[LegalUnit]:
        """법률 텍스트 파싱 - 개선된 버전"""
        self.units = []
        lines = text.split('\n')

        i = 0
        while i < len(lines):
            line = lines[i].strip()
            if not line:
                i += 1
                continue

            # 조 처리 (조와 항이 같은 줄에 있을 수 있음)
            jo_match = self.patterns['jo'].search(line)
            if jo_match:
                # 조 처리
                jo_number = jo_match.group(1)
                jo_title = jo_match.group(2)

                # 조 전체 텍스트 (제목 포함)
                jo_content = f"제{jo_number}({jo_title})"

                unit_path = f"제{jo_number}"
                full_id = f"{self.law_name}::제{jo_number}" if self.law_name else f"제{jo_number}"

                jo_unit = LegalUnit(
                    unit_type=UnitType.JO,
                    unit_number=jo_number,
                    title=jo_title,
                    content=jo_content,
                    unit_path=unit_path,
                    full_id=full_id,
                    parent_id=self.law_name if self.law_name else None,
                    revision_dates=[],
                    metadata={'line_number': i}
                )

                self.units.append(jo_unit)
                self.current_jo = jo_unit
                self.current_hang = None
                self.current_ho = None

                # 같은 줄에 항이 있는지 확인
                remaining_text = line[jo_match.end():].strip()
                if remaining_text:
                    hang_match = self.patterns['hang'].search(remaining_text)
                    if hang_match:
                        # 항 처리
                        hang_number = hang_match.group(1)
                        hang_content = remaining_text[hang_match.start():]

                        # 개정 이력 추출
                        revisions = self._extract_revisions(hang_content)
                        # 개정 표시 제거
                        hang_content = self.patterns['revision'].sub('', hang_content).strip()
                        # 항 번호 뒤의 내용만 추출
                        hang_content = hang_content[1:].strip()

                        unit_path = f"{self.current_jo.unit_path}_{hang_number}"
                        full_id = f"{self.current_jo.full_id}::{hang_number}"

                        hang_unit = LegalUnit(
                            unit_type=UnitType.HANG,
                            unit_number=hang_number,
                            title=None,
                            content=hang_content,
                            unit_path=unit_path,
                            full_id=full_id,
                            parent_id=self.current_jo.full_id,
                            revision_dates=revisions,
                            metadata={'line_number': i}
                        )

                        self.units.append(hang_unit)
                        self.current_hang = hang_unit
                        self.current_ho = None

                i += 1
                continue

            # 항 처리 (독립된 줄)
            hang_match = self.patterns['hang'].match(line)
            if hang_match and self.current_jo:
                hang_number = hang_match.group(1)
                hang_content = line[hang_match.end():].strip()

                # 개정 이력 추출
                revisions = self._extract_revisions(hang_content)
                # 개정 표시 제거
                hang_content = self.patterns['revision'].sub('', hang_content).strip()

                # 다음 줄들도 같은 항의 내용일 수 있음
                full_content = self._get_full_content(hang_content, i, lines)

                unit_path = f"{self.current_jo.unit_path}_{hang_number}"
                full_id = f"{self.current_jo.full_id}::{hang_number}"

                hang_unit = LegalUnit(
                    unit_type=UnitType.HANG,
                    unit_number=hang_number,
                    title=None,
                    content=full_content,
                    unit_path=unit_path,
                    full_id=full_id,
                    parent_id=self.current_jo.full_id,
                    revision_dates=revisions,
                    metadata={'line_number': i}
                )

                self.units.append(hang_unit)
                self.current_hang = hang_unit
                self.current_ho = None
                i += 1
                continue

            # 호 처리
            ho_match = self.patterns['ho'].match(line)
            if ho_match and self.current_hang:
                ho_number = ho_match.group(1)
                ho_content = ho_match.group(2)

                # 다음 줄들도 같은 호의 내용일 수 있음
                full_content = self._get_full_content(ho_content, i, lines)

                unit_path = f"{self.current_hang.unit_path}_제{ho_number}호"
                full_id = f"{self.current_hang.full_id}::제{ho_number}호"

                ho_unit = LegalUnit(
                    unit_type=UnitType.HO,
                    unit_number=ho_number,
                    title=None,
                    content=full_content,
                    unit_path=unit_path,
                    full_id=full_id,
                    parent_id=self.current_hang.full_id,
                    revision_dates=[],
                    metadata={
                        'line_number': i,
                        'referenced_laws': self._extract_law_references(full_content)
                    }
                )

                self.units.append(ho_unit)
                self.current_ho = ho_unit
                i += 1
                continue

            # 목 처리
            mok_match = self.patterns['mok'].match(line)
            if mok_match and self.current_ho:
                mok_char = mok_match.group(1)
                mok_content = mok_match.group(2)

                # 다음 줄들도 같은 목의 내용일 수 있음
                full_content = self._get_full_content(mok_content, i, lines)

                unit_path = f"{self.current_ho.unit_path}_{mok_char}목"
                full_id = f"{self.current_ho.full_id}::{mok_char}목"

                mok_unit = LegalUnit(
                    unit_type=UnitType.MOK,
                    unit_number=mok_char,
                    title=None,
                    content=full_content,
                    unit_path=unit_path,
                    full_id=full_id,
                    parent_id=self.current_ho.full_id,
                    revision_dates=[],
                    metadata={'line_number': i}
                )

                self.units.append(mok_unit)
                i += 1
                continue

            # 어떤 패턴도 매치되지 않으면 이전 단위의 내용에 추가
            if self.units and not self._is_new_structure(line):
                self.units[-1].content += " " + line

            i += 1

        return self.units

    def _is_new_structure(self, line: str) -> bool:
        """새로운 구조 요소인지 확인"""
        return (self.patterns['jo'].search(line) is not None or
                self.patterns['hang'].match(line) is not None or
                self.patterns['ho'].match(line) is not None or
                self.patterns['mok'].match(line) is not None)

    def _get_full_content(self, initial_content: str, start_index: int, lines: List[str]) -> str:
        """여러 줄에 걸친 내용 수집 - 개선된 버전"""
        content = initial_content
        i = start_index + 1

        while i < len(lines):
            next_line = lines[i].strip()

            # 빈 줄은 무시
            if not next_line:
                i += 1
                continue

            # 다음 구조 요소를 만나면 중단
            if self._is_new_structure(next_line):
                break

            content += " " + next_line
            i += 1

        return content.strip()

    def _extract_revisions(self, text: str) -> List[str]:
        """개정 이력 추출"""
        matches = self.patterns['revision'].findall(text)
        revisions = []
        for match in matches:
            if '개정' in match or '신설' in match or '삭제' in match:
                # 날짜 추출
                dates = re.findall(r'\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.?', match)
                revisions.extend(dates)
        return revisions

    def _extract_law_references(self, text: str) -> List[str]:
        """인용 법률 추출"""
        return self.patterns['law_reference'].findall(text)

    def to_postgresql_format(self) -> List[Dict]:
        """PostgreSQL 저장 형식으로 변환"""
        result = []
        for unit in self.units:
            result.append({
                'law_name': self.law_name,
                'unit_type': unit.unit_type.value,
                'unit_number': unit.unit_number,
                'unit_path': unit.unit_path,
                'full_id': unit.full_id,
                'parent_id': unit.parent_id,
                'title': unit.title,
                'content': unit.content,
                'revision_dates': unit.revision_dates,
                'metadata': json.dumps(unit.metadata, ensure_ascii=False)
            })
        return result

    def print_tree(self):
        """파싱 결과를 트리 형태로 출력"""
        print("\n" + "=" * 80)
        print("파싱 결과 트리 구조")
        print("=" * 80)

        for unit in self.units:
            indent = ""
            symbol = ""

            if unit.unit_type == UnitType.JO:
                symbol = "📁"
                indent = ""
            elif unit.unit_type == UnitType.HANG:
                symbol = "📄"
                indent = "  "
            elif unit.unit_type == UnitType.HO:
                symbol = "📌"
                indent = "    "
            elif unit.unit_type == UnitType.MOK:
                symbol = "📍"
                indent = "      "

            title = f"({unit.title})" if unit.title else ""
            content_preview = unit.content[:40] + "..." if len(unit.content) > 40 else unit.content

            print(f"{indent}{symbol} {unit.unit_type.value} {unit.unit_number} {title}")
            print(f"{indent}   └─ {content_preview}")

            if unit.revision_dates:
                print(f"{indent}   └─ 개정: {', '.join(unit.revision_dates)}")

    def print_hierarchy(self):
        """계층 구조 상세 출력"""
        print("\n" + "=" * 80)
        print("계층 구조 상세")
        print("=" * 80)

        for unit in self.units:
            print(f"\n[{unit.unit_type.value}] {unit.unit_number}")
            print(f"  경로: {unit.unit_path}")
            print(f"  ID: {unit.full_id}")
            if unit.parent_id:
                print(f"  상위: {unit.parent_id}")
            print(f"  내용: {unit.content[:100]}...")


# TODO: Chunker 구현
class LegalChunker:
    """법률 텍스트 청킹 클래스"""

    def __init__(self, max_tokens: int = 512, overlap_tokens: int = 50):
        self.max_tokens = max_tokens
        self.overlap_tokens = overlap_tokens

    def chunk_units(self, units: List[LegalUnit]) -> List[Dict]:
        """파싱된 단위를 청크로 변환"""
        chunks = []

        for unit in units:
            # 간단한 토큰 추정 (실제로는 tiktoken 또는 KoBERT tokenizer 사용)
            estimated_tokens = len(unit.content.split()) * 2  # 한국어는 대략 2배

            if estimated_tokens <= self.max_tokens:
                # 짧은 단위는 그대로 하나의 청크로
                chunks.append({
                    'chunk_id': f"chunk_{len(chunks) + 1:04d}",
                    'source_path': unit.unit_path,
                    'source_id': unit.full_id,
                    'content': unit.content,
                    'unit_type': unit.unit_type.value,
                    'estimated_tokens': estimated_tokens
                })
            else:
                # 긴 단위는 문장 단위로 분할
                sentences = unit.content.split('. ')
                current_chunk = ""
                current_tokens = 0

                for sentence in sentences:
                    sentence_tokens = len(sentence.split()) * 2

                    if current_tokens + sentence_tokens <= self.max_tokens:
                        current_chunk += sentence + ". "
                        current_tokens += sentence_tokens
                    else:
                        if current_chunk:
                            chunks.append({
                                'chunk_id': f"chunk_{len(chunks) + 1:04d}",
                                'source_path': unit.unit_path,
                                'source_id': unit.full_id,
                                'content': current_chunk.strip(),
                                'unit_type': unit.unit_type.value,
                                'estimated_tokens': current_tokens
                            })
                        current_chunk = sentence + ". "
                        current_tokens = sentence_tokens

                # 마지막 청크 추가
                if current_chunk:
                    chunks.append({
                        'chunk_id': f"chunk_{len(chunks) + 1:04d}",
                        'source_path': unit.unit_path,
                        'source_id': unit.full_id,
                        'content': current_chunk.strip(),
                        'unit_type': unit.unit_type.value,
                        'estimated_tokens': current_tokens
                    })

        return chunks


# TODO: Neo4j 관계 추출
class LegalRelationExtractor:
    """법률 관계 추출 클래스"""

    def extract_citations(self, units: List[LegalUnit]) -> List[Dict]:
        """인용 관계 추출"""
        relations = []

        for unit in units:
            # 법률 인용 찾기
            referenced_laws = unit.metadata.get('referenced_laws', [])
            for ref_law in referenced_laws:
                relations.append({
                    'from_id': unit.full_id,
                    'to_id': ref_law,
                    'relation_type': 'CITES',
                    'context': unit.unit_type.value
                })

            # 조항 참조 찾기 (제O조, 제O항 패턴)
            references = re.findall(r'제(\d+조(?:의\d+)?)', unit.content)
            for ref in references:
                if ref != unit.unit_number:  # 자기 참조 제외
                    relations.append({
                        'from_id': unit.full_id,
                        'to_id': f"{unit.full_id.split('::')[0]}::제{ref}",
                        'relation_type': 'REFERENCES',
                        'context': 'internal_reference'
                    })

        return relations

    def extract_hierarchy(self, units: List[LegalUnit]) -> List[Dict]:
        """계층 관계 추출"""
        relations = []

        for unit in units:
            if unit.parent_id:
                relations.append({
                    'from_id': unit.parent_id,
                    'to_id': unit.full_id,
                    'relation_type': 'CONTAINS',
                    'context': f"{unit.unit_type.value} 포함"
                })

        return relations


# 사용 예시
if __name__ == "__main__":
    # 샘플 텍스트
    sample_text = """
제3조(적용 제외) ① 다음 각 호의 어느 하나에 해당하는 건축물에는 이 법을 적용하지 아니한다. <개정 2016. 1. 19., 2019. 11. 26.>
1. 「문화유산의 보존 및 활용에 관한 법률」에 따른 지정문화유산이나 임시지정문화유산
2. 철도나 궤도의 선로 부지(敷地)에 있는 다음 각 목의 시설
가. 운전보안시설
나. 철도 선로의 위나 아래를 가로지르는 보행시설
다. 플랫폼
3. 고속도로 통행료 징수시설
② 「국토의 계획 및 이용에 관한 법률」에 따른 도시지역 외의 지역은 제44조부터 제47조까지를 적용하지 아니한다.

제4조(건축위원회) ① 국토교통부장관, 시ㆍ도지사 및 시장ㆍ군수ㆍ구청장은 다음 각 호의 사항을 심의하기 위하여 건축위원회를 두어야 한다.
1. 이 법과 조례의 제정ㆍ개정 및 시행에 관한 중요 사항
2. 건축물의 건축등과 관련된 분쟁의 조정
"""

    # 파서 생성 및 파싱
    parser = KoreanLawParser(law_name="건축법")
    units = parser.parse(sample_text)

    # 결과 출력
    print("=== 파싱 결과 ===")
    parser.print_tree()

    print("\n=== PostgreSQL 저장 형식 ===")
    for item in parser.to_postgresql_format()[:3]:  # 처음 3개만
        print(f"full_id: {item['full_id']}")
        print(f"content: {item['content'][:50]}...")
        print("---")

    # 파일로 저장
    postgresql_data = parser.to_postgresql_format()
    
    # JSON 파일 저장
    with open('법률파싱결과.json', 'w', encoding='utf-8') as f:
        json.dump(postgresql_data, f, ensure_ascii=False, indent=2)
    print(f"\n✅ JSON 파일 저장완료: 법률파싱결과.json ({len(postgresql_data)}개 항목)")

    # Markdown 파일 저장
    with open('법률파싱결과.md', 'w', encoding='utf-8') as f:
        f.write(f"# {parser.law_name} 파싱 결과\n\n")
        f.write(f"총 {len(units)}개의 법률 단위가 파싱되었습니다.\n\n")
        
        for unit in units:
            f.write(f"## {unit.unit_type.value} {unit.unit_number}")
            if unit.title:
                f.write(f" ({unit.title})")
            f.write(f"\n\n")
            f.write(f"**ID:** {unit.full_id}  \n")
            f.write(f"**경로:** {unit.unit_path}  \n")
            if unit.parent_id:
                f.write(f"**상위 단위:** {unit.parent_id}  \n")
            if unit.revision_dates:
                f.write(f"**개정일:** {', '.join(unit.revision_dates)}  \n")
            f.write(f"\n**내용:**\n{unit.content}\n\n---\n\n")
    
    print(f"✅ Markdown 파일 저장완료: 법률파싱결과.md")

    # TXT 파일 저장
    with open('법률파싱결과.txt', 'w', encoding='utf-8') as f:
        f.write(f"{parser.law_name} 파싱 결과\n")
        f.write("=" * 50 + "\n\n")
        
        for unit in units:
            f.write(f"[{unit.unit_type.value}] {unit.unit_number}")
            if unit.title:
                f.write(f" ({unit.title})")
            f.write(f"\n")
            f.write(f"ID: {unit.full_id}\n")
            f.write(f"경로: {unit.unit_path}\n")
            if unit.parent_id:
                f.write(f"상위: {unit.parent_id}\n")
            if unit.revision_dates:
                f.write(f"개정: {', '.join(unit.revision_dates)}\n")
            f.write(f"내용: {unit.content}\n")
            f.write("-" * 80 + "\n\n")
    
    print(f"✅ TXT 파일 저장완료: 법률파싱결과.txt")