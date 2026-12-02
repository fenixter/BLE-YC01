"""Constants for YC01 BLE."""

DOMAIN = "ble_yc01"

CONF_LOCAL_NAME = "local_name"

# Advertised local name prefixes of the supported testers.
MODEL_YC01 = "BLE-YC01"
MODEL_C600 = "BLE-C600"
SUPPORTED_NAME_PREFIXES = (MODEL_YC01, MODEL_C600)

# While the device is advertising, read it this often (seconds).
POLL_INTERVAL = 10

# The device counts as "on" while its last advertisement is not older than
# this (seconds). It stops advertising while we are connected, so this must
# be comfortably longer than one read.
ADVERTISEMENT_MAX_AGE = 30

# Upper bound for one connect + read + disconnect cycle (seconds).
READ_TIMEOUT = 30
