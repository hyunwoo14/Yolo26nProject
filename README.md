# ESP32 미니카 MQTT 공격 실험 프로그램

이 프로그램은 본인이 관리하는 테스트 네트워크에서 Raspberry Pi Mosquitto에 익명으로 연결하고, ESP32 코드와 같은 `car/cmd` 토픽에 `GO` 또는 `STOP`을 발행합니다. 기존 ESP32 코드는 수정하지 않습니다.

## ESP32 코드와 맞춘 설정

- 브로커 주소: Raspberry Pi IP (ESP32 코드의 `MQTT_BROKER`와 같은 값)
- 포트: `1883` (ESP32 코드의 `MQTT_PORT`)
- 토픽: `car/cmd` (ESP32 코드의 `MQTT_TOPIC`)
- 메시지: 대문자 `GO` 또는 `STOP` (ESP32의 `msg == "GO"` / `msg == "STOP"` 처리와 일치)
- MQTT 버전: 3.1.1, 익명 접속 (ESP32의 `mqtt.connect("esp32-car")`처럼 계정 정보 없이 연결)

프로그램은 다음 결과를 각각 `logs` 폴더에 기록합니다.

- MQTT 브로커 연결 및 익명 접속 거부 여부
- 발행한 명령과 QoS 1 발행 응답
- ESP32 시리얼 모니터에서 `명령 받음: GO` 또는 `명령 받음: STOP`을 확인했는지
- 미니카가 실제로 명령대로 동작했는지

## 설치 및 실행

PowerShell에서 라이브러리를 설치합니다.

```powershell
py -m pip install paho-mqtt
```

프로그램 파일이 있는 폴더에서 실행합니다.

```powershell
py mqtt_attack_test.py
```

Raspberry Pi의 IP를 입력하고, 포트 입력을 비우면 `1883`을 사용합니다. 로그 파일은 `logs/mqtt_experiment_log.csv`이며, 이전 형식의 로그가 이미 있으면 새 형식은 `logs/mqtt_experiment_log_v2.csv`에 저장됩니다.

## Raspberry Pi IP 확인

Raspberry Pi에서 실행합니다.

```bash
hostname -I
```

ESP32 코드 주석의 `172.20.10.2`는 고정된 주소라고 가정하지 말고 현재 Raspberry Pi 주소와 비교하세요. PC와 Raspberry Pi가 같은 테스트 네트워크에 연결되어 있어야 하며, 입력할 주소는 공격자 PC 주소가 아니라 Raspberry Pi 주소입니다.

## 실험 순서

1. Raspberry Pi의 Mosquitto와 ESP32를 실행하고, ESP32 시리얼 모니터에서 Wi-Fi 및 MQTT 연결 상태를 확인합니다.
2. 이 프로그램에서 브로커 연결 성공을 확인합니다.
3. 바퀴를 바닥에서 띄워 고정하고, STOP을 발행해 정지 상태를 확인합니다.
4. GO를 선택하고 확인 질문에 `y`를 입력합니다. ESP32 코드는 GO 수신 후 모터를 계속 구동하므로 바로 STOP을 발행하세요.
5. 매 발행 후 시리얼 모니터의 `명령 받음: ...` 출력과 실제 바퀴 동작을 각각 입력합니다.
6. `logs/mqtt_experiment_log.csv` 또는 `logs/mqtt_experiment_log_v2.csv`를 확인합니다.

MQTT QoS 1 응답은 브로커가 발행을 확인했다는 뜻입니다. ESP32 수신이나 모터 동작까지 보장하지 않습니다. ESP32 코드는 수신 명령을 PC에 되돌려 보내지 않으므로 시리얼 모니터와 실제 동작을 직접 확인해 기록해야 합니다.

## 익명 접속 및 권한 실험

인증이 없는 테스트 설정에서는 익명 연결 후 GO/STOP 수신 여부를 살펴봅니다. 인증을 요구하는 설정에서는 이 Python 프로그램뿐 아니라, 코드에서 계정 정보를 보내지 않는 ESP32도 브로커에 연결되지 않습니다. 따라서 인증이 켜진 실험에서는 차량 반응을 기대하지 말고 익명 연결이 거부되는지만 확인하세요. 이 프로그램은 계정 입력, 인증 우회, 비밀번호 추측을 하지 않습니다.

MQTT 3.1.1 브로커가 토픽 발행 권한 거부를 클라이언트에 명확히 알리지 않을 수 있습니다. 발행 응답, Raspberry Pi의 Mosquitto 로그, ESP32 시리얼 출력을 함께 비교하세요.

## 오류 확인

- IP 주소 오류: `hostname -I`로 Raspberry Pi 주소를 다시 확인합니다.
- 시간 초과: 같은 Wi-Fi인지, Mosquitto가 실행 중인지, TCP `1883` 접근이 허용되는지 확인합니다.
- 연결 거부: 브로커 IP/포트와 Raspberry Pi Mosquitto 상태를 확인합니다.
- 인증/접속 거부: 익명 접속이 허용되는 브로커 설정인지 확인합니다. 인증 정보를 입력해 우회하지 않습니다.
- 발행했지만 ESP32 로그가 없음: ESP32가 MQTT에 연결됐는지, 토픽이 `car/cmd`인지, 브로커 구독/발행 권한을 확인합니다.
- ESP32 로그는 있지만 차가 움직이지 않음: 모터 드라이버, 배터리, 배선, 핀 설정을 별도로 점검합니다.
