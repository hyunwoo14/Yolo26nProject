"""익명 MQTT 연결과 GO/STOP 발행을 시험하는 터미널 프로그램."""

import csv
import socket
import threading
from datetime import datetime
from pathlib import Path

import paho.mqtt.client as mqtt


TOPIC = "car/cmd"                 # ESP32 코드의 MQTT_TOPIC과 동일
ALLOWED_COMMANDS = ("GO", "STOP") # ESP32 수신 코드의 대소문자와 동일
LOG_DIR = Path(__file__).with_name("logs")
LOG_FILE = LOG_DIR / "mqtt_experiment_log.csv"
LOG_COLUMNS = [
    "datetime", "broker_ip", "broker_port", "topic", "event",
    "connection", "auth_denied", "command", "publish_result",
    "esp32_serial_received", "car_operation_confirmed",
]
CONNECT_TIMEOUT = 5
PUBLISH_TIMEOUT = 5


def now_text():
    """현재 PC의 현지 날짜와 시간을 반환한다."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def write_log(broker_ip, port, event, connection, auth_denied,
              command="", publish_result="", esp32_received="미확인", car_result="미확인"):
    """브로커, 발행, ESP32 수신, 차량 동작 결과를 CSV에 기록한다."""
    LOG_DIR.mkdir(exist_ok=True)
    log_path = LOG_FILE
    if log_path.exists():
        # 이전 버전 로그의 열 구성을 덮어쓰지 않도록 새 스키마 파일을 사용한다.
        with log_path.open("r", newline="", encoding="utf-8-sig") as file:
            old_columns = next(csv.reader(file), [])
        if old_columns != LOG_COLUMNS:
            log_path = LOG_FILE.with_name("mqtt_experiment_log_v2.csv")

    new_file = not log_path.exists()
    with log_path.open("a", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=LOG_COLUMNS)
        if new_file:
            writer.writeheader()
        writer.writerow({
            "datetime": now_text(), "broker_ip": broker_ip, "broker_port": port,
            "topic": TOPIC, "event": event, "connection": connection,
            "auth_denied": auth_denied, "command": command,
            "publish_result": publish_result,
            "esp32_serial_received": esp32_received,
            "car_operation_confirmed": car_result,
        })


def explain_connect_error(error):
    """연결 예외를 네트워크 오류 유형별로 설명한다."""
    if isinstance(error, socket.gaierror):
        return "IP 주소 오류: Raspberry Pi의 IP 주소를 확인하세요."
    if isinstance(error, (socket.timeout, TimeoutError)):
        return "네트워크 시간 초과: Wi-Fi, 브로커 포트, 방화벽을 확인하세요."
    if isinstance(error, ConnectionRefusedError):
        return "연결 거부: Raspberry Pi에서 Mosquitto가 실행 중인지 확인하세요."
    return f"네트워크 연결 오류: {error}"


def ask_yes_no(prompt):
    """y/n/미확인 입력을 표준화해 기록용 문자열로 반환한다."""
    answer = input(prompt).strip().lower()
    if answer in ("y", "yes"):
        return "예"
    if answer in ("n", "no"):
        return "아니요"
    return "미확인"


class MqttExperiment:
    """Mosquitto에 익명으로 연결하고 GO/STOP 명령을 발행한다."""

    def __init__(self, broker_ip, port):
        self.broker_ip = broker_ip
        self.port = port
        self.client = None
        self.connected = False
        self.auth_denied = False
        self.connect_event = threading.Event()
        self.last_reason = ""

    def connect(self):
        """계정 정보 없이 연결하고 성공 또는 실패를 출력 및 기록한다."""
        self.connected = False
        self.auth_denied = False
        self.last_reason = ""
        self.connect_event.clear()
        self.client = mqtt.Client(client_id="mqtt-experiment-test", protocol=mqtt.MQTTv311)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        try:
            # username_pw_set을 호출하지 않으므로 익명 접속을 시도한다.
            self.client.connect(self.broker_ip, self.port, keepalive=30)
            self.client.loop_start()
            if not self.connect_event.wait(CONNECT_TIMEOUT):
                print("MQTT 연결 응답 시간 초과: 브로커 네트워크와 로그를 확인하세요.")
                write_log(self.broker_ip, self.port, "연결", "시간 초과", "확인 불가")
                self.client.loop_stop()
                return False

            if self.connected:
                print(f"MQTT 연결 성공: {self.broker_ip}:{self.port} (익명 접속)")
                write_log(self.broker_ip, self.port, "연결", "성공", "아니요")
                return True

            if self.auth_denied:
                print(f"MQTT 인증/접속 거부: {self.last_reason}")
            else:
                print(f"MQTT 연결 실패: {self.last_reason or '브로커가 연결을 거부했습니다.'}")
            write_log(self.broker_ip, self.port, "연결", "실패",
                      "예" if self.auth_denied else "아니요")
            self.client.loop_stop()
            return False
        except (OSError, mqtt.MQTTException) as error:
            print(explain_connect_error(error))
            write_log(self.broker_ip, self.port, "연결", "실패", "확인 불가")
            return False

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        """브로커의 MQTT 3.1.1 연결 결과를 저장한다."""
        code = getattr(reason_code, "value", reason_code)
        self.connected = (code == 0)
        if not self.connected:
            self.last_reason = str(reason_code)
            # MQTT 3.1.1 코드 4는 잘못된 인증 정보, 5는 권한 없음이다.
            self.auth_denied = code in (4, 5)
        self.connect_event.set()

    def _on_disconnect(self, client, userdata, disconnect_flags=None,
                       reason_code=None, properties=None):
        """브로커 연결이 끊기면 연결 상태를 갱신한다."""
        self.connected = False

    def publish(self, command):
        """GO/STOP 한 건을 발행하고 수신 및 실제 동작 여부를 별도로 기록한다."""
        if command not in ALLOWED_COMMANDS:
            print("허용되지 않은 명령입니다.")
            return
        if not self.connected:
            print("브로커 연결이 없어 재연결을 시도합니다.")
            if not self.connect():
                write_log(self.broker_ip, self.port, "발행", "실패",
                          "예" if self.auth_denied else "확인 불가", command,
                          "실패: 브로커 연결 안 됨")
                return

        try:
            info = self.client.publish(TOPIC, payload=command, qos=1, retain=False)
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                publish_result = f"실패: 클라이언트 오류 코드 {info.rc}"
            else:
                info.wait_for_publish(timeout=PUBLISH_TIMEOUT)
                publish_result = ("QoS 1 응답 수신" if info.is_published()
                                  else "시간 초과: 발행 응답 미확인")

            print(f"명령 발행: topic={TOPIC}, payload={command}")
            print(f"발행 결과: {publish_result}")
            if info.is_published():
                print("주의: 브로커 응답은 ESP32 수신이나 차량 동작을 보장하지 않습니다.")

            esp32_received = ask_yes_no(
                "ESP32 시리얼 모니터에서 '명령 받음: " + command + "'를 확인했나요? (y/n/Enter=미확인): "
            )
            car_result = ask_yes_no(
                "실제 미니카가 명령대로 동작했나요? (y/n/Enter=미확인): "
            )
            write_log(self.broker_ip, self.port, "발행", "성공" if self.connected else "연결 끊김",
                      "아니요", command, publish_result, esp32_received, car_result)
        except (OSError, mqtt.MQTTException) as error:
            publish_result = f"실패: {error}"
            print("발행 오류:", publish_result)
            write_log(self.broker_ip, self.port, "발행", "실패", "확인 불가",
                      command, publish_result)

    def close(self):
        """MQTT 네트워크 루프를 정리하고 연결을 닫는다."""
        if self.client is not None:
            try:
                self.client.disconnect()
                self.client.loop_stop()
            except (OSError, mqtt.MQTTException):
                pass


def main():
    """브로커 입력, 연결, 메뉴 실행 및 종료를 처리한다."""
    broker_ip = input("Raspberry Pi MQTT Broker IP: ").strip()
    if not broker_ip:
        print("브로커 IP를 입력해야 합니다.")
        return
    port_text = input("MQTT Port [1883]: ").strip()
    try:
        port = int(port_text or "1883")
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        print("포트는 1~65535 사이 숫자로 입력하세요.")
        return

    experiment = MqttExperiment(broker_ip, port)
    experiment.connect()
    try:
        while True:
            print("\n--- ESP32 MQTT 미니카 실험 ---")
            print("대상 토픽: car/cmd | 허용 페이로드: GO, STOP")
            print("1. GO 발행")
            print("2. STOP 발행")
            print("3. MQTT 연결 상태 확인")
            print("4. 종료")
            choice = input("선택: ").strip()
            if choice == "1":
                if input("GO는 모터를 계속 구동합니다. 바퀴를 띄웠고 발행할까요? (y/N): ").strip().lower() == "y":
                    experiment.publish("GO")
                else:
                    print("GO 발행을 취소했습니다.")
            elif choice == "2":
                # GO와 달리 STOP은 별도 확인 없이 선택 즉시 발행한다.
                experiment.publish("STOP")
            elif choice == "3":
                if experiment.connected:
                    print(f"연결 상태: 연결됨 ({broker_ip}:{port}, 익명)")
                else:
                    print("연결 상태: 끊김. 재연결을 시도합니다.")
                    experiment.connect()
            elif choice == "4":
                break
            else:
                print("1~4 중에서 선택하세요.")
    except (KeyboardInterrupt, EOFError):
        print("\n프로그램을 종료합니다.")
    finally:
        experiment.close()


if __name__ == "__main__":
    main()
