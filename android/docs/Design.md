# Android UI Guidelines

Android 앱은 기본적으로 **Material Design 3**를 기준으로 설계한다.

---

# 1. Typography

## Font Size

텍스트 크기는 `sp`를 사용한다.

| 용도             |   권장 크기 |
| -------------- | ------: |
| Caption        | 12~13sp |
| Secondary Body |    14sp |
| Body           |    16sp |
| Section Title  | 18~22sp |
| Screen Title   | 24~32sp |

기본값:

```text
Body            16sp
Secondary Body  14sp
Caption         12sp
Section Title   20sp
Screen Title    24~28sp
```

특별한 이유가 없다면 **12sp 아래로 내리지 않는 것**이 좋다.

---

## Line Height

본문:

```text
14sp → 20~22sp
16sp → 24~26sp
```

대략 폰트 크기의 **1.4~1.6배**를 기준으로 한다.

제목:

```text
font size × 1.2~1.4
```

큰 제목일수록 line height를 좁게 잡는다.

## Text Spacing

### Line Height
- Body: font size × 1.4~1.6
- Title: font size × 1.2~1.4

### Letter Spacing
- Body: 기본값 사용
- Caption: 0~0.2sp 정도
- 큰 제목: 약간 좁게 사용 가능

### Paragraph Spacing
- 본문 문단 사이: 8~16dp
- 제목과 본문 사이: 8~12dp

---

# 2. Touch Target

Android의 기본 최소 터치 영역:

```text
48dp × 48dp
```

아이콘 자체는 작아도 된다.

```text
Icon       24dp
Touch Area 48dp
```

즉:

```text
보이는 크기 ≠ 터치 영역
```

작은 아이콘에는 padding을 추가해 터치 영역을 확보한다.

---

# 3. Spacing

기본적으로 **4dp / 8dp grid**를 사용하면 관리하기 쉽다.

```text
4dp
8dp
12dp
16dp
24dp
32dp
```

일반적인 요소 간 간격:

```text
최소       8dp
일반       16dp
큰 구분    24~32dp
```

서로 다른 버튼의 터치 영역이 겹치지 않도록 한다.

---

# 4. Button

| 종류        |  보이는 높이 | 최소 터치 영역 |
| --------- | ------: | -------: |
| Large CTA | 48~56dp |    ≥48dp |
| Medium    | 40~48dp |    ≥48dp |
| Small     | 32~40dp |    ≥48dp |

작은 버튼도 실제 clickable 영역은 **48dp 이상** 확보한다.

---

# 5. Bottom Navigation

Material 3에서는 `BottomNavigation` 대신 일반적으로 **NavigationBar**를 사용한다.

## 탭 개수

```text
권장: 3~5개
최대: 5개
```

5개를 초과하면 Navigation Drawer, Navigation Rail 등 다른 구조를 고려한다.

## 크기

Material 3 Navigation Bar의 대표적인 기준:

```text
Height    약 80dp
Icon      24dp
Label     약 12sp
```

시스템 navigation inset은 별도로 처리한다.

Jetpack Compose의 Material 3 `NavigationBar`를 사용하면 시스템 inset 처리를 활용할 수 있다.

## 상태 표현

현재 선택된 탭은 명확하게 구분한다.

예:

```text
색상
Container Indicator
Filled / Outlined Icon
Label 강조
```

단순히 색을 아주 미세하게 바꾸는 것만으로 상태를 표현하지 않는 것이 좋다.

---

# 6. Top App Bar

화면의 현재 위치와 주요 액션을 제공한다.

Material 3에는 다음 App Bar가 있다.

```text
TopAppBar
CenterAlignedTopAppBar
MediumTopAppBar
LargeTopAppBar
```

일반적인 Small Top App Bar는 대략:

```text
Height  64dp
Icon    24dp
```

## 구성

```text
Left
→ Back / Menu

Center 또는 Left
→ Screen Title

Right
→ 주요 Action
```

우측 액션이 많아지면 직접 나열하지 않고 overflow menu를 사용한다.

```text
권장 Visible Action: 1~2개
나머지: More Menu
```

## Large App Bar

큰 제목이 필요한 화면에서는 Large/Medium Top App Bar를 사용할 수 있다.

스크롤하면:

```text
Large Title
↓
Small Top App Bar
```

형태로 collapse시키는 패턴이 일반적이다.

---

# 7. Card

관련된 정보를 하나의 독립적인 영역으로 묶을 때 사용한다.

Material 3에서는:

```text
Card
ElevatedCard
OutlinedCard
```

등을 제공한다.

## Padding

일반적인 기준:

```text
기본      16dp
Compact   12dp
Loose     24dp
```

## Corner Radius

일반적으로:

```text
8~16dp
```

정도를 많이 사용한다.

Material 3 기본 Shape Token을 그대로 사용하는 것도 좋다.

대표적으로:

```text
약 12dp
```

수준의 medium corner가 자주 사용된다.

## Shadow

모든 카드에 강한 그림자를 넣을 필요는 없다.

우선순위:

```text
Surface Color
Border
Elevation
```

Material 3에서는 색상 차이와 elevation을 함께 이용해 계층을 표현한다.

강하고 검은 drop shadow는 피한다.

---

# 8. Font

기본적으로 시스템 폰트를 우선 사용한다.

```text
Roboto
Noto Sans KR
```

한글 중심 앱에서는 `Noto Sans KR` 계열도 사용하기 편하다.

---

# 9. Accessibility

텍스트:

```kotlin
// 수정: 텍스트 크기는 dp가 아닌 sp 사용
fontSize = 16.sp
```

터치 영역:

```text
Visual Icon    24dp
Touchable Area 48dp
```

사용자가 시스템 글꼴 크기를 변경했을 때 UI가 깨지지 않는지도 확인한다.

---

# Quick Reference

```text
Typography
────────────────
Body            16sp / 24sp
Secondary       14sp / 20sp
Caption         12sp / 16sp
Section Title   20sp
Screen Title    24~28sp

Touch
────────────────
Minimum Target  48dp
Icon            24dp

Spacing
────────────────
Small           8dp
Normal          16dp
Large           24dp

Button
────────────────
CTA             48~56dp
Touch Target    ≥48dp

Navigation
────────────────
Navigation Bar  ~80dp
Items           3~5
Icon            24dp
Label           ~12sp

Top App Bar
────────────────
Small           ~64dp
Icon            24dp
Actions         1~2

Card
────────────────
Padding         16dp
Radius          8~16dp
Typical         ~12dp
```
