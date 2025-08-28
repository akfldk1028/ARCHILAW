# 법규 텍스트 파서 명세 (Parsing Spec, KO)
**목표**: PDF/Word/웹에서 추출한 **통짜 텍스트**를 입력으로 받아, 대한민국 법규의 **조/항/호/목** 구조를 인식하여 **트리화 + 경로(full_id)**를 생성한다. 이 명세만으로 구현(언어 불문: Python/Node/Go 등) 가능하도록 규칙·정규식·상태머신·예시를 제공한다.

---

## 1) 범위(Scope)
- 입력: UTF-8 평문 텍스트(줄 단위).
- 출력: **정규화 JSON** (법령 단위의 트리 구조).  
- 인식 단위: **조(article) → 항(paragraph) → 호(item) → 목(subitem)**  
- 특수 섹션(부칙/별표/개정이유 등)은 *선택* 처리(아래 참고).

---

## 2) 파이프라인 (ASCII)

```
[Raw Text]
   |
   v
[Line Tokenizer]  -- 줄 단위로 분리, trim, 공백 정규화
   |
   v
[State Machine]
   +-----------------------------------------------+
   |  START → ARTICLE → PARAGRAPH → ITEM → SUBITEM |
   +-----------------------------------------------+
            |           |           |
            |           |           +-- (가. / 가) 일치 시 SUBITEM 생성
            |           +-- (제1항 / ① / (1) / 1) 일치 시 PARAGRAPH 생성
            +-- (제12조 / 제12조의2) 일치 시 ARTICLE 생성

[Accumulator]
- 현재 활성 노드에 본문을 이어붙임(정규화 공백 유지)
- 헤더 토큰(예: "제1항", "1.", "가.")은 본문에서 제거
```

상태 전이(요약):

```
+-------+  '제n조'         +-----------+  '제n항'/'①'/'(1)'/ '1)'  +---------+  '1.'/'1)'  +-----------+  '가.'/'가)'
|START  |--------------->  | ARTICLE A |-------------------------> | PARA P  |-----------> | ITEM I    |-----------> SUBITEM S
+-------+                  +-----------+                           +---------+             +-----------+
  |                              |                                       |                     |
  |<-- (기타 행은 무시)          |<-- (조 없이 항/호/목 등장 시 A/P/I 임시 생성 규칙) -->      |
```

---

## 3) 출력 JSON 스키마 (정규화)

```jsonc
{
  "law_id": "국토의_계획_및_이용에_관한_법률",    // 파일명/메타를 통해 부여
  "law_title": "국토의 계획 및 이용에 관한 법률",
  "units": [
    {
      "unit_type": "article",         // article | paragraph | item | subitem
      "unit_key": "12",               // 조/항/호/목의 원 키 (예: "12", "1", "가", "12의2")
      "heading": "도시관리계획",       // 선택: 조 표제(괄호 안)
      "text": "① ...",                // 헤더 토큰 제거 후 누적된 본문 (뒤 공백 제거)
      "children": [
        {
          "unit_type": "paragraph",
          "unit_key": "1",
          "text": "도시·군계획시설에 관한 사항 ...",
          "children": [
            {
              "unit_type": "item",
              "unit_key": "1",
              "text": "도로",
              "children": [
                { "unit_type": "subitem", "unit_key": "가", "text": "고속국도 ..." }
              ]
            }
          ]
        }
      ]
    }
  ]
}
```

> **unit_path 생성 규칙** (후처리 평탄화 시 사용):  
> `label(article,key)="제{key}조"` / `label(paragraph,key)="제{key}항"` / `label(item,key)="제{key}호"` / `label(subitem,key)="{key}목"`  
> 부모 경로 뒤에 `/`로 연결: `제12조/제1항/제2호/가목`

---

## 4) 정규식 규칙 (Regex Rules)

### 4.1 조(Article)
- **패턴**:  
  `^제(?P<num>\d+)(?:조의(?P<extra>\d+))?조(?:\s*\((?P<title>[^)]+)\))?`  
  - 매치 예: `제12조`, `제12조의2`, `제12조 (도시관리계획의 내용)`
  - `unit_key = num + ( "의" + extra if extra else "" )`
  - `heading = title(선택)`

### 4.2 항(Paragraph)
- **숫자 한글자 버전**: `^제(?P<num>\d+)항`
- **원형 숫자(①②…⑳)**: `^(?P<circled>[①-⑳])\s`  → 매핑표로 1~20 변환
- **괄호/닫힘 스타일**: `^\((?P<num>\d+)\)\s` 또는 `^(?P<num>\d+)\)\s`
- 위 3가지 **중 하나라도** 매치되면 **항**으로 간주.  
  본문은 **매치된 토큰 이후 텍스트**.

### 4.3 호(Item)
- **점/괄호 혼용**: `^\s*(?P<num>\d+)[\.\)]\s`  
  - 매치 예: `1. 내용`, `2) 내용`  
  - 본문은 매치 이후 텍스트

### 4.4 목(Subitem)
- **한글 자모 + 점/괄호**: `^\s*(?P<key>[가-하])[\.\)]\s`  
  - 매치 예: `가. 내용`, `나) 내용`

### 4.5 공통 후처리
- 본문 누적 전 `\s+`를 한 칸으로 정규화, 양끝 공백 제거
- 헤더 토큰(예: "제1항", "1.", "가.")은 본문에서 제거

---

## 5) 예외/복구 규칙 (Robustness)

1) **조 없이 항부터 시작** → 임시 `article("0")` 생성 후 하위에 부착  
2) **항 없이 호부터 시작** → 임시 `article("0")` → `paragraph("0")` 생성 후 부착  
3) **호 없이 목부터 시작** → 임시 `article("0")` → `paragraph("0")` → `item("0")` 생성 후 부착  
4) **헤더만 등장하고 본문 없음** → 빈 본문 허용 (추후 라인에서 계속 누적)  
5) **부칙/별표/개정이유**  
   - 기본: *미처리* (스킵)  
   - 필요 시: 별도 `unit_type: "annex"` 등을 추가하고 독립 트리로 보관  
6) **표·각주**: 텍스트 추출 단계에서 제거 또는 별도 필드에 저장(권장: 제거)

---

## 6) 상태머신 의사코드 (언어 불문)

```pseudo
init units=[], article=null, para=null, item=null

for each line in lines:
    ln = normalize(line)            // trim + collapse spaces
    if ln is empty: continue

    if ARTICLE_RE matches ln:
        key = m.num + ("의" + m.extra if extra else "")
        heading = m.title (optional)
        article = new_node("article", key, heading)
        units.append(article)
        para = null; item = null
        continue

    if PARAGRAPH_RE(제n항) OR CIRCLENUM_RE(①) OR PAREN_RE((1) or 1)):
        if article == null:
            article = new_node("article", "0"); units.append(article)
        pkey = resolved number
        para = new_node("paragraph", pkey)
        article.children.append(para)
        item = null
        rest = ln[matched_end:]
        if rest: para.text += rest + " "
        continue

    if ITEM_RE(1. or 1)):
        if para == null:
            if article == null:
                article = new_node("article","0"); units.append(article)
            para = new_node("paragraph","0"); article.children.append(para)
        item = new_node("item", m.num)
        para.children.append(item)
        rest = ln[matched_end:]
        if rest: item.text += rest + " "
        continue

    if SUBITEM_RE(가. or 가)):
        if item == null:
            if para == null:
                if article == null:
                    article = new_node("article","0"); units.append(article)
                para = new_node("paragraph","0"); article.children.append(para)
            item = new_node("item","0"); para.children.append(item)
        sub = new_node("subitem", m.key)
        item.children.append(sub)
        rest = ln[matched_end:]
        if rest: sub.text += rest + " "
        continue

    // 본문 누적
    target = latest subitem if exists else item or para or article
    if target != null:
        target.text += ln + " "
```

---

## 7) 샘플 입력 → 기대 출력

### 7.1 입력
```
제12조(도시관리계획의 내용)
① 도시관리계획은 다음 각 호의 사항을 포함한다.
1. 도로
2) 공원
가. 어린이공원
나) 근린공원

제13조의2(특례)
(1) 국토교통부장관은 필요한 경우 고시할 수 있다.
2. 관계 서류의 제출
```

### 7.2 기대 정규화(JSON 개요)
```jsonc
{
  "law_id": "국토계획법",
  "law_title": "국토의 계획 및 이용에 관한 법률",
  "units": [
    {
      "unit_type":"article","unit_key":"12","heading":"도시관리계획의 내용","text":"",
      "children":[
        {"unit_type":"paragraph","unit_key":"1","text":"도시관리계획은 다음 각 호의 사항을 포함한다. ",
         "children":[
           {"unit_type":"item","unit_key":"1","text":"도로 "},
           {"unit_type":"item","unit_key":"2","text":"공원 ",
             "children":[
               {"unit_type":"subitem","unit_key":"가","text":"어린이공원 "},
               {"unit_type":"subitem","unit_key":"나","text":"근린공원 "}
             ]
           }
         ]
        }
      ]
    },
    {
      "unit_type":"article","unit_key":"13의2","heading":"특례","text":"",
      "children":[
        {"unit_type":"paragraph","unit_key":"1","text":"국토교통부장관은 필요한 경우 고시할 수 있다. ",
         "children":[
           {"unit_type":"item","unit_key":"2","text":"관계 서류의 제출 "}
         ]
        }
      ]
    }
  ]
}
```

생성 가능한 `unit_path` 예시:
- `제12조/제1항/제2호/가목`
- `제13의2조/제1항/제2호`

---

## 8) 수용 기준 (Acceptance Criteria)

- [ ] **헤더 인식**: `제n조(표제)`, `제n조의m`, `제n항`, `①`, `(1)`, `1)` 를 정확히 헤더로 인식한다.
- [ ] **본문 누적**: 헤더 토큰 제거 후 나머지 텍스트를 해당 노드의 `text`에 누적한다(마지막에 trim).
- [ ] **암시적 부모 생성**: 상위가 없을 때 0번 키로 임시 부모를 생성한다.
- [ ] **경로 생성**: 평탄화 시 `unit_path`를 `제n조/제m항/...` 형식으로 만든다.
- [ ] **공백 정규화**: 다중 공백/탭/줄바꿈은 하나의 공백으로 축약하되, 문장부호는 보존한다.
- [ ] **비헤더 라인 처리**: 현재 활성 노드(있다면)에 본문으로 누적한다.
- [ ] **성능**: 1만 라인 이하 텍스트에서 선형 시간(O(N)) 처리.

---

## 9) 확장(옵션)

- **특수 섹션**: `부칙`, `별표`, `서식`, `개정이유` 등을 `unit_type: "annex"`로 별도 트리 보관
- **인용 추출**: 본문에서 `"○○법 제n조(제m항)"`, `"대법원 20xx다xxxxx"` 패턴 정규식 추가 추출
- **표 제목/각주**: 제거하거나 별도 필드로 보관

---

## 10) 테스트 벡터(간단)

```
입력: "제1조(목적)\n이 법은 ...\n② 이 법의 적용은 ..."
기대: article(key=1, heading=목적) / paragraph(key=2, text="이 법의 적용은 ...")
```

```
입력: "1. 정의\n가) 사용자란 ...\n나. 운영자란 ..."
기대: paragraph(0) 자동 생성 → item(1) → subitem(가, 나)
```

---

## 11) 구현 메모
- 유니코드 원형 숫자(①~⑳) 매핑표 필요.
- 한글 자모 범위 `[가-하]`는 보통 가~하(ㄱ계열)로 충분하나, 필요 시 확장.
- PDF 추출 품질 이슈(개행/하이픈 분리) → **사전 정규화 단계**에서 하이픈 줄바꿈 보정 권장.
