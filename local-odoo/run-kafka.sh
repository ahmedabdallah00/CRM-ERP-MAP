#!/bin/bash
# Start local Kafka (no docker-compose required)
set -e
cd "$(dirname "$0")"

NETWORK="unido-odoo-net"
ZK="unido-kafka-zookeeper"
KAFKA="unido-kafka"
CMD="${1:-start}"

docker_net() {
  docker network inspect "$NETWORK" >/dev/null 2>&1 || docker network create "$NETWORK"
}

start_zookeeper() {
  if ! docker ps -a --format '{{.Names}}' | grep -q "^${ZK}$"; then
    echo "Starting Zookeeper..."
    docker run -d --name "$ZK" --network "$NETWORK" \
      -e ZOOKEEPER_CLIENT_PORT=2181 \
      confluentinc/cp-zookeeper:7.6.0
    sleep 6
  elif ! docker ps --format '{{.Names}}' | grep -q "^${ZK}$"; then
    docker start "$ZK"
    sleep 4
  fi
}

wait_for_kafka() {
  echo "Waiting for Kafka broker to be ready..."
  for _ in $(seq 1 30); do
    if docker exec "$KAFKA" kafka-broker-api-versions --bootstrap-server localhost:9092 >/dev/null 2>&1; then
      echo "Kafka broker ready."
      return 0
    fi
    sleep 2
  done
  echo "ERROR: Kafka did not become ready in time."
  docker logs "$KAFKA" 2>&1 | tail -10
  exit 1
}

start_kafka() {
  if docker ps --format '{{.Names}}' | grep -q "^${KAFKA}$"; then
    echo "Kafka already running."
    wait_for_kafka
    return 0
  fi

  docker rm -f "$KAFKA" 2>/dev/null || true

  echo "Starting Kafka (host :9092, docker network :29092)..."
  docker run -d --name "$KAFKA" --network "$NETWORK" \
    -p 9092:9092 \
    -e KAFKA_BROKER_ID=1 \
    -e KAFKA_ZOOKEEPER_CONNECT="${ZK}:2181" \
    -e KAFKA_LISTENER_SECURITY_PROTOCOL_MAP=PLAINTEXT:PLAINTEXT,PLAINTEXT_HOST:PLAINTEXT \
    -e KAFKA_LISTENERS=PLAINTEXT://0.0.0.0:29092,PLAINTEXT_HOST://0.0.0.0:9092 \
    -e KAFKA_ADVERTISED_LISTENERS=PLAINTEXT://unido-kafka:29092,PLAINTEXT_HOST://localhost:9092 \
    -e KAFKA_INTER_BROKER_LISTENER_NAME=PLAINTEXT \
    -e KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR=1 \
    confluentinc/cp-kafka:7.6.0

  wait_for_kafka
}

case "$CMD" in
  start)
    docker_net
    start_zookeeper
    start_kafka
    echo ""
    echo "Kafka ready:"
    echo "  Host/laptop:  localhost:9092"
    echo "  Odoo Docker:  unido-kafka:29092"
    echo ""
    echo "Odoo Settings → bootstrap: unido-kafka:29092"
    echo "Test: ./run-docker.sh test && $0 consume"
    ;;
  reset)
    echo "Resetting Kafka + Zookeeper..."
    docker rm -f "$KAFKA" "$ZK" 2>/dev/null || true
    docker_net
    start_zookeeper
    start_kafka
    echo "Reset complete."
    ;;
  stop)
    docker stop "$KAFKA" "$ZK" 2>/dev/null || true
    echo "Stopped."
    ;;
  status)
    docker ps -a --filter name=unido-kafka --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
    ;;
  consume)
    if ! docker ps --format '{{.Names}}' | grep -q "^${KAFKA}$"; then
      echo "Kafka not running. Run: $0 reset"
      exit 1
    fi
    wait_for_kafka
    echo "Reading rfid.geo.events (max 5 messages, 20s timeout)..."
    docker exec "$KAFKA" kafka-console-consumer \
      --bootstrap-server localhost:9092 \
      --topic rfid.geo.events \
      --from-beginning \
      --max-messages 5 \
      --timeout-ms 20000
    ;;
  enable-odoo)
    if ! docker ps --format '{{.Names}}' | grep -q "^unido-odoo-db$"; then
      echo "ERROR: Odoo DB not running. Run: ./run-docker.sh start"
      exit 1
    fi
    docker exec unido-odoo-db psql -U odoo -d textile_local -c "
      INSERT INTO ir_config_parameter (key, value, create_uid, write_uid, create_date, write_date)
      VALUES ('industrial_rfid_tracking.kafka_enabled', 'True', 1, 1, NOW(), NOW())
      ON CONFLICT (key) DO UPDATE SET value = 'True';
      UPDATE ir_config_parameter SET value = 'unido-kafka:29092'
        WHERE key = 'industrial_rfid_tracking.kafka_bootstrap_servers';
    "
    echo "Odoo Kafka enabled → unido-kafka:29092"
    ;;
  demo)
    echo "=== Full Kafka demo pipeline ==="
    ./run-docker.sh start
    "$0" reset
    "$0" enable-odoo
    docker exec -u root unido-odoo pip install kafka-python --break-system-packages -q 2>/dev/null || true
    echo "Sending test RFID events..."
    ./run-docker.sh test
    echo "Waiting 5s for publish..."
    sleep 5
    echo "=== Kafka messages (rfid.geo.events) ==="
    docker exec "$KAFKA" kafka-console-consumer \
      --bootstrap-server localhost:9092 \
      --topic rfid.geo.events \
      --from-beginning \
      --max-messages 2 \
      --timeout-ms 15000 2>&1 | grep '^{' || echo "(no messages yet — check RFID Tracking → Kafka Outbox in Odoo)"
    ;;
  *)
    echo "Usage: $0 {start|reset|stop|status|consume|enable-odoo|demo}"
    exit 1
    ;;
esac
