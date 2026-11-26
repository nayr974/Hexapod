// Bring-up for the Teensy 4.1. Over USB serial it blinks the LED, prints a
// line a second with the link state and the address, and echoes back
// anything it receives. Over Ethernet it takes a DHCP lease, answers ping,
// and runs a TCP echo server on port 7. The build stamp in the banner shows
// which build is running.
//
// The PHY's 50 MHz reference clock comes from the processor, so the link
// (and the switch's port light) only comes up once Ethernet.begin() runs.

#include <Arduino.h>
#include <QNEthernet.h>

using namespace qindesign::network;

namespace {

constexpr uint32_t kTickMs = 1000;
constexpr uint16_t kEchoPort = 7;
constexpr char kHostname[] = "hexapod-teensy";

uint32_t last_tick_ms = 0;
uint32_t tick_count = 0;

EthernetServer echo_server{kEchoPort};
EthernetClient echo_client;

void printIp(const char* label, const IPAddress& ip) {
  Serial.printf("%s %u.%u.%u.%u", label, ip[0], ip[1], ip[2], ip[3]);
}

const char* hardwareName(EthernetHardwareStatus status) {
  switch (status) {
    case EthernetTeensy41:
      return "teensy 4.1 phy";
    case EthernetNoHardware:
      return "none found";
    default:
      return "other";
  }
}

void onLinkState(bool up) {
  Serial.printf("ethernet: link %s\r\n", up ? "up" : "down");
}

void onAddressChanged() {
  Serial.print("ethernet: address");
  printIp("", Ethernet.localIP());
  printIp(", mask", Ethernet.subnetMask());
  printIp(", gateway", Ethernet.gatewayIP());
  Serial.printf(", dhcp %s\r\n", Ethernet.isDHCPActive() ? "yes" : "no");
}

void serviceEcho() {
  if (!echo_client) {
    echo_client = echo_server.accept();
    if (echo_client) {
      printIp("tcp echo: client", echo_client.remoteIP());
      Serial.printf(":%u connected\r\n", echo_client.remotePort());
    }
    return;
  }

  // write() is partial when the send buffer is full, so read only what can
  // be sent: TCP's window then pushes back on the sender instead of bytes
  // being dropped, and the loop never blocks.
  uint8_t buf[256];
  bool wrote = false;
  for (;;) {
    const int room = min(echo_client.availableForWrite(),
                         static_cast<int>(sizeof(buf)));
    const int n = min(echo_client.available(), room);
    if (n <= 0) {
      break;
    }
    const int got = echo_client.read(buf, static_cast<size_t>(n));
    if (got <= 0) {
      break;
    }
    const size_t sent = echo_client.write(buf, static_cast<size_t>(got));
    if (sent != static_cast<size_t>(got)) {
      Serial.printf("tcp echo: dropped %u bytes\r\n",
                    static_cast<unsigned>(got - sent));
    }
    wrote = true;
  }
  if (wrote) {
    echo_client.flush();
  }

  if (!echo_client.connected()) {
    echo_client.stop();
    Serial.print("tcp echo: client closed\r\n");
  }
}

}  // namespace

void setup() {
  pinMode(LED_BUILTIN, OUTPUT);
  Serial.begin(115200);  // USB CDC; the baud rate is ignored.

  // Wait briefly for a host to open the port, but never block: later this
  // board runs with no USB host attached.
  while (!Serial && millis() < 2000) {
  }

  Serial.printf("hello from teensy 4.1, build %s %s, cpu %lu MHz\r\n",
                __DATE__, __TIME__, F_CPU_ACTUAL / 1000000UL);

  uint8_t mac[6];
  Ethernet.macAddress(mac);
  Serial.printf("ethernet: mac %02x:%02x:%02x:%02x:%02x:%02x\r\n", mac[0],
                mac[1], mac[2], mac[3], mac[4], mac[5]);

  Ethernet.onLinkState(onLinkState);
  Ethernet.onAddressChanged(onAddressChanged);
  Ethernet.setHostname(kHostname);

  // Non-blocking: DHCP completes in the background and onAddressChanged
  // reports the lease.
  if (!Ethernet.begin()) {
    Serial.print("ethernet: begin failed\r\n");
  } else {
    echo_server.begin();
  }
  Serial.printf("ethernet: hardware %s, hostname %s, tcp echo on port %u\r\n",
                hardwareName(Ethernet.hardwareStatus()), kHostname, kEchoPort);
}

void loop() {
  const uint32_t now = millis();
  if (now - last_tick_ms >= kTickMs) {
    last_tick_ms = now;
    ++tick_count;
    digitalToggle(LED_BUILTIN);
    Serial.printf("tick %lu, uptime %lu ms, die %.1f C, link %s", tick_count,
                  now, tempmonGetTemp(), Ethernet.linkState() ? "up" : "down");
    printIp(", ip", Ethernet.localIP());
    Serial.print("\r\n");
  }

  serviceEcho();

  while (Serial.available() > 0) {
    const int c = Serial.read();
    Serial.write(static_cast<uint8_t>(c));
  }
}
