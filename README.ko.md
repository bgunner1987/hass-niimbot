<!-- hass-standards:header:start -->
# Niimbot for Home Assistant

imagespec 레이아웃을 Niimbot Bluetooth 프린터로 전송해 라벨을 인쇄하는 Home Assistant 커스텀 통합입니다.

[English](README.md) | **한국어**

<!-- hass-standards:badges:start -->
[![Release](https://img.shields.io/github/v/release/eigger/hass-niimbot?style=flat)](https://github.com/eigger/hass-niimbot/releases)
[![HACS Default](https://img.shields.io/badge/HACS-Default-41BDF5?style=flat)](#설치)
[![Home Assistant minimum](https://img.shields.io/badge/HA-%E2%89%A5%202026.12.0-41BDF5?style=flat)](hacs.json)
[![Tests](https://img.shields.io/github/actions/workflow/status/eigger/hass-niimbot/tests.yml?branch=master&style=flat&label=Tests)](https://github.com/eigger/hass-niimbot/actions/workflows/tests.yml)
[![Validate](https://img.shields.io/github/actions/workflow/status/eigger/hass-niimbot/validate.yml?branch=master&style=flat&label=Validate)](https://github.com/eigger/hass-niimbot/actions/workflows/validate.yml)
[![License](https://img.shields.io/github/license/eigger/hass-niimbot?style=flat)](LICENSE)
[![Downloads](https://img.shields.io/github/downloads/eigger/hass-niimbot/latest/total?style=flat&color=41BDF5&label=Downloads)](https://github.com/eigger/hass-niimbot/releases)
<!-- hass-standards:badges:end -->
<!-- hass-standards:header:end -->

| B1 / B1 Pro | B21 Pro | D110 |
|---|---|---|
| <img src="docs/images/b1.jpg" width="280" alt="B1 / B1 Pro"> | <img src="docs/images/b21pro.jpg" width="280" alt="B21 Pro"> | <img src="docs/images/d110.jpg" width="280" alt="D110"> |

## 요구사항

- **Home Assistant:** 2026.12.0 이상.
- **Bluetooth:** 연결 가능한 Home Assistant Bluetooth 어댑터 또는 활성 ESPHome Bluetooth 프록시.
- **기기:** 지원되는 Niimbot BLE 프린터.

<!-- ha-marketplace:exclude-start -->
## 설치

<!-- hass-standards:installation:start -->
[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=eigger&repository=hass-niimbot)
<!-- hass-standards:installation:end -->

1. 위 배지를 클릭해 마켓플레이스에서 저장소를 엽니다.
2. 저장소를 직접 추가하려면 **설정 → 마켓플레이스 → 링크에서 추가**에서 <https://github.com/eigger/hass-niimbot>을 입력합니다. 안내가 표시되면 GitHub 계정을 연결합니다.
3. **설치**를 선택합니다. 재시작 안내가 표시되면 Home Assistant를 재시작합니다. 설치가 끝나면 [설정](#설정)으로 이동합니다.
<!-- ha-marketplace:exclude-end -->

## 설정

프린터 전원을 켜고 절전 상태에서 깨운 뒤 NIIMBOT 휴대폰 앱의 연결을 해제합니다. **설정 → 기기 및 서비스 → 통합 추가 → Niimbot**에서 발견된 프린터를 선택합니다.

### 설정 항목

| 항목 | 설명 |
|---|---|
| Device | 추가할 프린터입니다. 직접 추가할 때만 표시되며, 자동으로 발견된 프린터는 이미 선택되어 있습니다. |
| Keep BLE Connection | 폴링과 인쇄 후에도 연결을 유지합니다. 인쇄가 빨리 시작되지만 프린터 배터리가 더 빨리 소모되고 다른 앱은 연결할 수 없습니다. 기본값은 꺼짐입니다. |
| Fetch Label Info Online | 장착된 라벨의 제품 코드로 NIIMBOT에서 이름과 크기를 조회합니다. 기본값은 꺼짐입니다. |

추가하기 전에 Home Assistant가 프린터에 한 번 연결해 확인하므로, 양식이 닫힐 때까지 프린터를 켜 두세요.

### 옵션

**설정 → 기기 및 서비스 → Niimbot → 구성**에서 **Keep BLE Connection**과 **Fetch Label Info Online**을 나중에 바꿀 수 있으며, 다음 옵션이 추가됩니다.

| 옵션 | 설명 |
|---|---|
| Allow AI printing | AI 에이전트가 이 프린터로 실제 라벨을 인쇄하도록 허용합니다. [AI 에이전트 / MCP](#ai-에이전트-mcp)를 참고하세요. 기본값은 꺼짐입니다. |

[Bluetooth 프록시 설정](https://github.com/eigger/blesession/blob/main/docs/bluetooth.ko.md), [Niimbot 설정(영어)](docs/setup.md#bluetooth-connection), [문제 해결](docs/troubleshooting.ko.md)을 참고하세요.

## 빠른 시작

통합 옵션에서 **Fetch Label Info Online**을 켜고 **Cloud Label Info** 조회가 성공하면 장착된 라벨 크기를 자동으로 사용합니다. **개발자 도구 → 액션**에서 프린터를 대상으로 다음 예제를 실행합니다.

```yaml
action: niimbot.print
target:
  device_id: <your device>
data:
  payload:
    - type: text
      value: Hello World!
      x: 10
      y: 10
      size: 28
```

[페이로드 안내](docs/payload.ko.md), [예제 모음 (영어)](examples/README.md), [액션 매개변수 (영어)](docs/actions.md), [imagespec 요소 참조 (영어)](https://github.com/eigger/imagespec/blob/main/docs/elements.md)에서 인쇄·자동화 예제를 확인할 수 있습니다.

## 지원 프린터

이 통합은 Bluetooth Low Energy로 Niimbot 프린터와 통신합니다.

- **확인됨:** B1, B1 Pro, B2 Pro, B21 Pro, D110.
- **동작할 수 있음:** [기기 참조 (영어)](docs/devices.md)에 있는 다른 Niimbot 모델. 인쇄 폭, 농도, 라벨 종류가 정리되어 있습니다.
- **동작을 기대하기 어려움:** ID가 51xxx, 52xxx, 53xxx 범위인 모델(예: B11, S1, S3, B50, T6, T7, T8). 다른 프로토콜을 쓰는 타사 하드웨어입니다. USB나 Wi-Fi 인쇄는 지원하지 않습니다.

## 지원 기능

프린터마다 기기 하나가 만들어집니다. 엔티티는 모델에 따라 다르며 자세한 내용은 [엔티티 참조 (영어)](docs/entities.md)에 있습니다.

- **센서:** 배터리, 라벨 종류, 인쇄 농도와 속도, 인쇄 진행률과 시간, 마지막 오류, 마지막 실패, 오류 횟수. 롤의 RFID 태그를 읽는 프린터에는 남은·사용한·전체 라벨 수가, 리본 프린터에는 리본의 같은 값이 추가됩니다.
- **바이너리 센서:** 연결, 덮개, 용지, RFID, 리본.
- **이미지:** 마지막으로 인쇄하거나 미리 본 라벨.
- **선택:** 자동 종료 시간. **스위치:** 연결음.
- **버튼:** 설정 초기화, 테스트 페이지, 보정(지원 모델만).
- **이벤트:** 다른 라벨 롤이 감지되면 이벤트 버스에 `niimbot_roll_changed`가 발생합니다.

### 액션

- `niimbot.print`는 페이로드를 렌더링해 인쇄하거나 미리보기만 돌려줍니다.
- `niimbot.refresh_info`는 프린터 설정과 기기 정보를 다시 읽습니다.

모든 필드, 대상, 응답은 [액션 (영어)](docs/actions.md)에 설명되어 있습니다.

## 활용 예

- 스크립트, 대시보드 버튼, 음성 명령으로 보관함·식품·주소 라벨을 인쇄합니다.
- 어떤 일이 생기면 라벨을 인쇄합니다. 예를 들어 병을 채운 날짜를 인쇄합니다.
- 라벨 롤이나 배터리가 떨어지기 전에 알림을 받습니다.
- 실제 라벨을 쓰기 전에 Home Assistant에서 모양을 확인합니다.

## 자동화 예제

라벨 롤이 거의 떨어지면 알립니다.

```yaml
alias: Label roll almost empty
triggers:
  - trigger: numeric_state
    entity_id: sensor.<your printer>_labels_remaining
    below: 10
actions:
  - action: notify.send_message
    target:
      entity_id: notify.<your phone>
    data:
      message: "Only {{ trigger.to_state.state }} labels left on the roll."
```

버튼 도우미로 오늘 날짜를 인쇄합니다.

```yaml
alias: Print a date label
triggers:
  - trigger: state
    entity_id: input_button.date_label
actions:
  - action: niimbot.print
    target:
      device_id: <your device>
    data:
      width: 400
      height: 240
      payload:
        - type: text
          value: "{{ now().strftime('%Y-%m-%d') }}"
          x: 20
          y: 90
          size: 60
```

더 많은 예제는 [예제 모음 (영어)](examples/README.md)에 있습니다.

## 데이터 갱신

이 통합은 10분마다 Bluetooth로 프린터를 폴링하고, 인쇄할 때마다 다시 읽습니다. **Keep BLE Connection**이 꺼져 있으면 폴링이나 인쇄할 때만 연결하고 끝나면 연결을 끊습니다.

대부분의 Niimbot 프린터는 작업 사이에 스스로 꺼집니다. 그동안에도 폴링은 계속되며, 배터리 잔량이나 남은 라벨 수처럼 꺼져 있는 동안 변하지 않는 값은 마지막으로 알려진 상태를 계속 보여 줍니다. 덮개 같은 실시간 값은 사용할 수 없음이 됩니다. **Connection**은 지금 프린터가 연결되어 있는지 보여 줍니다. [프린터가 꺼져 있을 때 (영어)](docs/entities.md)를 참고하세요.

<a name="ai-에이전트-mcp"></a>

## AI 에이전트 / MCP

이 통합구성요소는 **Niimbot** LLM API를 등록합니다. AI 에이전트가 라벨 프린터를 확인하고 라벨을 디자인해 미리 볼 수 있습니다. 다음 중 한 곳에서 켭니다.

- **Assist:** 설정 > 음성 어시스턴트 > 어시스턴트 > *Home Assistant 제어*에서 **Niimbot**을 추가합니다.
- **MCP 서버:** [Model Context Protocol Server](https://www.home-assistant.io/integrations/mcp_server/) 통합구성요소를 추가하고 노출할 API로 **Niimbot**을 선택합니다(API 전용 엔드포인트는 `/api/mcp/niimbot`).

도구: `list_printers`(프린터, 라벨 크기, 소모품, 배터리, 마지막 오류), `get_payload_guide`(흑백 1비트 라벨용 요소 참조), `print_label`.

- **관리자 전용.** 모든 도구가 호출자가 활성 관리자인지 확인합니다.
- **미리보기 우선.** `print_label`은 기본적으로(`preview=true`) 렌더링만 하고 그림을 돌려줍니다. 에이전트가 `preview=false`로 다시 호출하기 전에는 아무것도 인쇄되지 않습니다.
- **인쇄는 프린터별 옵트인.** 인쇄는 라벨을 소모하고 되돌릴 수 없으므로 *AI 인쇄 허용*(설정 > 기기 및 서비스 > Niimbot > 구성)이 기본적으로 **꺼져** 있습니다. 꺼져 있어도 에이전트는 프린터 조회와 미리보기는 할 수 있습니다.
- **제한.** 호출당 최대 3장, 프린터당 30초에 한 번 인쇄(미리보기는 5초에 한 번)입니다. 프린트헤드보다 넓은 라벨은 프린터에 연결하기 전에 거부됩니다.
- **신뢰할 수 없는 페이로드.** 에이전트가 작성한 내용은 자원이 제한된 자식 프로세스에서 축소된 요소 집합(`plot` 제외 전부), 로컬 파일 없이, 공개 `https` 이미지만 사용해 렌더링됩니다.

<a name="주요-제한사항"></a>

## 중요 제한사항

대표 확인 모델은 B1, B1 Pro, B2 Pro, B21 Pro, D110입니다. 다른 모델·펌웨어는 동작이 다를 수 있습니다. 모델별 DPI, 크기, 회전, 농도와 자동 크기 우선순위는 [라벨 크기 안내 (영어)](docs/label-sizing.md), 전체 모델·용지 종류는 [기기 참조 (영어)](docs/devices.md)를 확인하세요.

온라인 라벨 조회는 기본적으로 꺼져 있습니다. 켜면 라벨 제품 바코드만 NIIMBOT 카탈로그에 전송합니다. 조회가 실패하면 크기를 직접 지정하세요. 기존 `400×240` px 기본값은 모든 라벨에 맞지 않습니다. BLE 전송 성공이 실제 인쇄 품질 검증을 뜻하지는 않습니다.

- 라벨은 흑백으로 인쇄됩니다. 2색 롤의 두 번째 색은 사용하지 않습니다.
- 꺼진 프린터를 Home Assistant에서 켤 수 없습니다.
- 프린터는 한 번에 하나의 Bluetooth 연결만 받습니다.

## 문제 해결

| 문제 | 해결 방법 |
|---|---|
| 프린터를 찾을 수 없음 | 프린터를 켜고 어댑터나 활성 프록시 가까이에 두고, 휴대폰의 NIIMBOT 앱을 닫습니다. |
| 추가할 때 연결에 실패함 | 다른 앱이나 Home Assistant가 아직 연결되어 있습니다. 연결을 끊고 전원 버튼을 누른 뒤 다시 시도합니다. |
| 라벨이 인쇄되지 않음 | **Last Failure**의 속성을 엽니다. `likely_cause`에 확인할 내용이 있습니다. |
| 엔티티를 사용할 수 없음 | 프린터가 꺼져 있습니다. 켠 뒤 다음 폴링에서 돌아오며, `niimbot.refresh_info`를 실행하면 바로 돌아옵니다. |

버그를 제보할 때는 Niimbot 통합 페이지의 **⋮ → 진단 다운로드**를 사용하세요. 주소, 일련번호, 태그 ID는 파일에서 제거됩니다. 실패별 자세한 설명은 [문제 해결 안내](docs/troubleshooting.ko.md)에 있습니다.

## 통합 제거

1. **설정 → 기기 및 서비스 → Niimbot**에서 프린터의 **⋮** 메뉴를 열고 **삭제**를 선택합니다.
2. 통합 자체를 제거하려면 먼저 모든 프린터를 삭제합니다. 그다음 **설정 → 마켓플레이스**에서 **Niimbot**을 열고 **제거**를 선택한 뒤 Home Assistant를 재시작합니다.

프린터의 설정은 그대로 남습니다.

<a name="문서와-지원"></a>

## 문서

- [문서 목록 (영어)](docs/README.md)
- [설정과 옵션 (영어)](docs/setup.md)
- [문제 해결](docs/troubleshooting.ko.md) ([English](docs/troubleshooting.md))
- [개발과 테스트 (영어)](CONTRIBUTING.md)

<!-- hass-standards:support:start -->
## 지원

- [Issues](https://github.com/eigger/hass-niimbot/issues): 버그를 신고하거나 기능을 요청하세요.
- [Discussions](https://github.com/eigger/hass-niimbot/discussions): 질문하고 사용 경험을 공유하세요.
<!-- hass-standards:support:end -->

<!-- hass-standards:related-projects:start -->
## 관련 프로젝트

- [imagespec](https://github.com/eigger/imagespec): 페이로드 렌더러와 요소 참조
- [niimblue](https://github.com/MultiMote/niimblue): Niimbot 프로토콜 구현
- [Stash](https://github.com/eigger/stash): Niimbot 인쇄를 지원하는 재고 관리 도구
<!-- hass-standards:related-projects:end -->

<!-- hass-standards:license:start -->
## 라이선스

[MIT License](LICENSE) 라이선스로 배포됩니다.
<!-- hass-standards:license:end -->
