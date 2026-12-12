DEVICE_DATA = {
    "manufacturer": "Perfect Aire",
    "supportedModels": [
        "RG10A(D2S)/BGEFU1",
    ],
    "defaultController": "Broadlink",
    "commandsEncoding": "Generic",
    "minTemperature": 60,
    "maxTemperature": 86,
    "precision": 1,
    "operationModes": [
        "cool",
        "heat",
        "auto",
        "dry",
    ],
    "fanModes": [
        "auto",
        "low",
        "low_medium",
        "medium",
        "medium_high",
        "high",
    ],
    "swingModes": [
        "on",
        "top",
        "upper",
        "middle",
        "lower",
        "bottom",
    ],
    "actions": [
        "turbo_mode_on",
        "turbo_mode_off",
        "toggle_display",
        "start_self_cleaning",
    ],
}


def bit_reverse_byte(b):
    return int(f"{b:08b}"[::-1], 2)


def short_command(pkt):
    return (
        "nec",
        "tp=533,t0=517,t1=1568,ph=4367,pl=4272,cm=3,a=2,pg=5097",
        [
            pkt,
            pkt,
        ],
    )


def swing_command(swing_mode):
    swing_map = {
        "on": [0x9D, 0xAF, 0x20],
        "top": [0x9D, 0xAF, 0x54],
        "upper": [0x9D, 0xAF, 0xD4],
        "middle": [0x9D, 0xAF, 0x34],
        "lower": [0x9D, 0xAF, 0xB4],
        "bottom": [0x9D, 0xAF, 0x74],
    }
    if swing_mode not in swing_map:
        raise ValueError(f"Unknown swing mode: {swing_mode}")

    return short_command(swing_map[swing_mode])


def command(hvac_mode, swing_mode, fan_mode, temp, action=None):
    if hvac_mode == "off":
        return short_command([0x4D, 0xDE, 0x07])

    if action is not None:
        match action:
            case "turbo_mode_on":
                return short_command([0x9D, 0xAF, 0x80])
            case "turbo_mode_off":
                return short_command([0x9D, 0xAF, 0x40])
            case "toggle_display":
                return short_command([0x9D, 0xAF, 0x90])
            case "start_self_cleaning":
                return short_command([0x9D, 0xAF, 0xF2])
            case _:
                raise ValueError(f"Unknown action: {action}")

    # 2. Mode Constraints
    # Auto and Dry force Fan to Auto
    if hvac_mode in ["auto", "dry"]:
        fan_mode = "auto"

    # 3. Lookup Tables

    # Packet 1, Byte 4: "Coarse" Temp
    p1_temp_map = {
        60: 0x00,
        61: 0x00,
        62: 0x00,
        63: 0x00,
        64: 0x08,
        65: 0x08,
        66: 0x0C,
        67: 0x0C,
        68: 0x04,
        69: 0x04,
        70: 0x06,
        71: 0x06,
        72: 0x0E,
        73: 0x0A,
        74: 0x0A,
        75: 0x02,
        76: 0x02,
        77: 0x03,
        78: 0x03,
        79: 0x0B,
        80: 0x0B,
        81: 0x09,
        82: 0x01,
        83: 0x01,
        84: 0x05,
        85: 0x05,
        86: 0x0D,
    }

    # Packet 2, Byte 2: "Fine Tune" Temp Bit
    p2_fine_tune_map = {
        60: 0x00,
        61: 0x04,
        62: 0x00,
        63: 0x04,
        64: 0x00,
        65: 0x04,
        66: 0x00,
        67: 0x04,
        68: 0x00,
        69: 0x04,
        70: 0x00,
        71: 0x04,
        72: 0x00,
        73: 0x00,
        74: 0x04,
        75: 0x00,
        76: 0x04,
        77: 0x00,
        78: 0x04,
        79: 0x00,
        80: 0x04,
        81: 0x00,
        82: 0x00,
        83: 0x04,
        84: 0x00,
        85: 0x04,
        86: 0x00,
    }

    # Fan Configuration Map
    # Key: Fan Mode
    # Value: (Packet 1 Header Byte, Packet 2 Fan Byte)
    fan_config = {
        # Auto: P1=FD, P2=66
        "auto": (0xFD, 0x66),
        # Low (20%): P1=FF, P2=28
        "low": (0xFF, 0x28),
        # Low-Mid (40%): P1=F9, P2=14
        "low_medium": (0xF9, 0x14),
        # Mid (60%): P1=FA, P2=3C
        "medium": (0xFA, 0x3C),
        # Mid-High (80%): P1=FC, P2=0A
        "medium_high": (0xFC, 0x0A),
        # High (100%): P1=FC, P2=26
        "high": (0xFC, 0x26),
    }

    # 4. Get Fan Parameters
    p1_fan_header, p2_fan_byte = fan_config.get(fan_mode, (0xFD, 0x66))

    # 5. Build PACKET 1 (Header)
    p1_b0 = 0x4D
    p1_b1 = 0xB2
    p1_b2 = p1_fan_header
    p1_b3 = (~p1_b2) & 0xFF  # Byte 3 is always inverse of Byte 2

    p1_b4 = p1_temp_map.get(int(temp), 0x00)

    # Apply Mode Offsets to P1 Byte 4
    if hvac_mode == "heat":
        p1_b4 = (p1_b4 + 0x30) & 0xFF
    elif hvac_mode == "auto":
        p1_b2 = 0xF8  # Auto mode changes the header entirely
        p1_b3 = 0x07
        p1_b4 = (p1_b4 + 0x10) & 0xFF
    elif hvac_mode == "dry":
        p1_b2 = 0xF8  # Dry mode changes the header entirely
        p1_b3 = 0x07
        p1_b4 = (p1_b4 + 0x20) & 0xFF

    p1_b5 = (~p1_b4) & 0xFF  # Checksum is inverse of Byte 4

    packet1 = [p1_b0, p1_b1, p1_b2, p1_b3, p1_b4, p1_b5]

    # 6. Build PACKET 2 (Payload)
    p2_b0 = 0xAB

    # Auto/Dry Force specific Fan Bytes in P2
    if hvac_mode in ["auto", "dry"]:
        p2_fan_byte = 0xA6

    p2_b1 = p2_fan_byte
    p2_b2 = p2_fine_tune_map.get(int(temp), 0x00)

    # Byte 3: Standard is 0x80, but <= 61F it becomes 0x88
    # This logic was confirmed in your Cool 60/61 vs 62+ logs
    if int(temp) <= 61:
        p2_b3 = 0x88
    else:
        p2_b3 = 0x80

    p2_b4 = 0x00

    # Checksum Calculation (8-bit sum of bit-reversed bytes, bit-reversed back)
    p2_b5 = bit_reverse_byte(
        sum(bit_reverse_byte(b) for b in (p2_b0, p2_b1, p2_b2, p2_b3, p2_b4)) & 0xFF
    )

    packet2 = [p2_b0, p2_b1, p2_b2, p2_b3, p2_b4, p2_b5]

    # 7. Final Sequence
    # Remote sequence is P1, P1, P2
    return (
        "nec",
        "tp=534,t0=518,t1=1567,ph=4356,pl=4283,pg=5081",
        [
            packet1,
            packet1,
            packet2,
        ],
    )
