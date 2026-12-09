"""ARQUIVO GERADO por protocol/codegen.py a partir de protocol/spec/*.json — NÃO EDITE."""
# fmt: off

TELEMETRY_VERSION = 1
LAYOUT_VERSION = 1
PROTOCOL_VERSION = 1
WIRE_IDS = {'u8': 0, 'i8': 1, 'u16': 2, 'i16': 3, 'u32': 4, 'i32': 5, 'f32': 6}
FIELDS = [
    {'id': 0, 'key': 'rpm', 'wire': 'u16', 'scale': 1, 'unit': 'rpm', 'group': 'engine', 'label': 'RPM'},
    {'id': 1, 'key': 'rpm_max', 'wire': 'u16', 'scale': 1, 'unit': 'rpm', 'group': 'engine', 'label': 'RPM máximo'},
    {'id': 2, 'key': 'rpm_limit', 'wire': 'u16', 'scale': 1, 'unit': 'rpm', 'group': 'engine', 'label': 'Limite de giro'},
    {'id': 3, 'key': 'rpm_shift', 'wire': 'u16', 'scale': 1, 'unit': 'rpm', 'group': 'engine', 'label': 'RPM ideal de troca'},
    {'id': 4, 'key': 'rpm_idle', 'wire': 'u16', 'scale': 1, 'unit': 'rpm', 'group': 'engine', 'label': 'RPM de marcha lenta'},
    {'id': 5, 'key': 'gear', 'wire': 'i8', 'scale': 1, 'unit': '', 'group': 'vehicle', 'label': 'Marcha (-1=R, 0=N)'},
    {'id': 6, 'key': 'gear_count', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'vehicle', 'label': 'Número de marchas'},
    {'id': 7, 'key': 'speed_kmh', 'wire': 'u16', 'scale': 10, 'unit': 'km/h', 'group': 'vehicle', 'label': 'Velocidade'},
    {'id': 8, 'key': 'throttle_pct', 'wire': 'u8', 'scale': 2, 'unit': '%', 'group': 'vehicle', 'label': 'Acelerador'},
    {'id': 9, 'key': 'brake_pct', 'wire': 'u8', 'scale': 2, 'unit': '%', 'group': 'vehicle', 'label': 'Freio'},
    {'id': 10, 'key': 'clutch_pct', 'wire': 'u8', 'scale': 2, 'unit': '%', 'group': 'vehicle', 'label': 'Embreagem (100=pedal pressionado)'},
    {'id': 11, 'key': 'steering_deg', 'wire': 'i16', 'scale': 10, 'unit': '°', 'group': 'vehicle', 'label': 'Ângulo do volante'},
    {'id': 12, 'key': 'handbrake_pct', 'wire': 'u8', 'scale': 2, 'unit': '%', 'group': 'vehicle', 'label': 'Freio de mão'},
    {'id': 13, 'key': 'abs_level', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'vehicle', 'label': 'ABS (ajuste)'},
    {'id': 14, 'key': 'abs_active', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'vehicle', 'label': 'ABS atuando'},
    {'id': 15, 'key': 'tc_level', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'vehicle', 'label': 'Controle de tração (ajuste)'},
    {'id': 16, 'key': 'tc_active', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'vehicle', 'label': 'Controle de tração atuando'},
    {'id': 17, 'key': 'fuel_l', 'wire': 'u16', 'scale': 10, 'unit': 'L', 'group': 'fuel', 'label': 'Combustível restante'},
    {'id': 18, 'key': 'fuel_capacity_l', 'wire': 'u16', 'scale': 10, 'unit': 'L', 'group': 'fuel', 'label': 'Capacidade do tanque'},
    {'id': 19, 'key': 'fuel_per_lap_l', 'wire': 'u16', 'scale': 100, 'unit': 'L', 'group': 'fuel', 'label': 'Consumo por volta'},
    {'id': 20, 'key': 'fuel_laps_left', 'wire': 'u16', 'scale': 10, 'unit': 'voltas', 'group': 'fuel', 'label': 'Voltas restantes de combustível'},
    {'id': 21, 'key': 'water_temp_c', 'wire': 'i16', 'scale': 10, 'unit': '°C', 'group': 'engine', 'label': 'Temperatura da água'},
    {'id': 22, 'key': 'oil_temp_c', 'wire': 'i16', 'scale': 10, 'unit': '°C', 'group': 'engine', 'label': 'Temperatura do óleo'},
    {'id': 23, 'key': 'oil_press_kpa', 'wire': 'u16', 'scale': 10, 'unit': 'kPa', 'group': 'engine', 'label': 'Pressão do óleo'},
    {'id': 24, 'key': 'turbo_bar', 'wire': 'i16', 'scale': 100, 'unit': 'bar', 'group': 'engine', 'label': 'Pressão do turbo'},
    {'id': 25, 'key': 'lap', 'wire': 'u16', 'scale': 1, 'unit': '', 'group': 'race', 'label': 'Volta atual'},
    {'id': 26, 'key': 'laps_total', 'wire': 'u16', 'scale': 1, 'unit': '', 'group': 'race', 'label': 'Número de voltas'},
    {'id': 27, 'key': 'position', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'race', 'label': 'Posição'},
    {'id': 28, 'key': 'cars_count', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'race', 'label': 'Número de carros'},
    {'id': 29, 'key': 'lap_time_ms', 'wire': 'u32', 'scale': 1, 'unit': 'ms', 'group': 'race', 'label': 'Tempo da volta atual'},
    {'id': 30, 'key': 'last_lap_ms', 'wire': 'u32', 'scale': 1, 'unit': 'ms', 'group': 'race', 'label': 'Última volta'},
    {'id': 31, 'key': 'best_lap_ms', 'wire': 'u32', 'scale': 1, 'unit': 'ms', 'group': 'race', 'label': 'Melhor volta'},
    {'id': 32, 'key': 'delta_ms', 'wire': 'i32', 'scale': 1, 'unit': 'ms', 'group': 'race', 'label': 'Delta para a melhor volta'},
    {'id': 33, 'key': 'session_left_ms', 'wire': 'u32', 'scale': 1, 'unit': 'ms', 'group': 'race', 'label': 'Tempo restante de sessão'},
    {'id': 34, 'key': 'flag', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'race', 'label': 'Bandeira', 'enum': 'flag'},
    {'id': 35, 'key': 'pit_limiter', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'race', 'label': 'Limitador de pit'},
    {'id': 36, 'key': 'in_pit', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'race', 'label': 'No pit'},
    {'id': 37, 'key': 'drs_available', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'other', 'label': 'DRS disponível'},
    {'id': 38, 'key': 'drs_active', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'other', 'label': 'DRS aberto'},
    {'id': 39, 'key': 'ers_pct', 'wire': 'u8', 'scale': 2, 'unit': '%', 'group': 'other', 'label': 'Carga ERS'},
    {'id': 40, 'key': 'ers_mode', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'other', 'label': 'Modo ERS'},
    {'id': 41, 'key': 'tyre_temp_fl_c', 'wire': 'i16', 'scale': 10, 'unit': '°C', 'group': 'tyres', 'label': 'Temp. pneu DE'},
    {'id': 42, 'key': 'tyre_temp_fr_c', 'wire': 'i16', 'scale': 10, 'unit': '°C', 'group': 'tyres', 'label': 'Temp. pneu DD'},
    {'id': 43, 'key': 'tyre_temp_rl_c', 'wire': 'i16', 'scale': 10, 'unit': '°C', 'group': 'tyres', 'label': 'Temp. pneu TE'},
    {'id': 44, 'key': 'tyre_temp_rr_c', 'wire': 'i16', 'scale': 10, 'unit': '°C', 'group': 'tyres', 'label': 'Temp. pneu TD'},
    {'id': 45, 'key': 'tyre_press_fl_kpa', 'wire': 'u16', 'scale': 10, 'unit': 'kPa', 'group': 'tyres', 'label': 'Pressão pneu DE'},
    {'id': 46, 'key': 'tyre_press_fr_kpa', 'wire': 'u16', 'scale': 10, 'unit': 'kPa', 'group': 'tyres', 'label': 'Pressão pneu DD'},
    {'id': 47, 'key': 'tyre_press_rl_kpa', 'wire': 'u16', 'scale': 10, 'unit': 'kPa', 'group': 'tyres', 'label': 'Pressão pneu TE'},
    {'id': 48, 'key': 'tyre_press_rr_kpa', 'wire': 'u16', 'scale': 10, 'unit': 'kPa', 'group': 'tyres', 'label': 'Pressão pneu TD'},
    {'id': 49, 'key': 'tyre_wear_fl_pct', 'wire': 'u8', 'scale': 2, 'unit': '%', 'group': 'tyres', 'label': 'Desgaste pneu DE'},
    {'id': 50, 'key': 'tyre_wear_fr_pct', 'wire': 'u8', 'scale': 2, 'unit': '%', 'group': 'tyres', 'label': 'Desgaste pneu DD'},
    {'id': 51, 'key': 'tyre_wear_rl_pct', 'wire': 'u8', 'scale': 2, 'unit': '%', 'group': 'tyres', 'label': 'Desgaste pneu TE'},
    {'id': 52, 'key': 'tyre_wear_rr_pct', 'wire': 'u8', 'scale': 2, 'unit': '%', 'group': 'tyres', 'label': 'Desgaste pneu TD'},
    {'id': 53, 'key': 'brake_temp_fl_c', 'wire': 'i16', 'scale': 10, 'unit': '°C', 'group': 'tyres', 'label': 'Temp. freio DE'},
    {'id': 54, 'key': 'brake_temp_fr_c', 'wire': 'i16', 'scale': 10, 'unit': '°C', 'group': 'tyres', 'label': 'Temp. freio DD'},
    {'id': 55, 'key': 'brake_temp_rl_c', 'wire': 'i16', 'scale': 10, 'unit': '°C', 'group': 'tyres', 'label': 'Temp. freio TE'},
    {'id': 56, 'key': 'brake_temp_rr_c', 'wire': 'i16', 'scale': 10, 'unit': '°C', 'group': 'tyres', 'label': 'Temp. freio TD'},
    {'id': 57, 'key': 'g_lat', 'wire': 'i16', 'scale': 100, 'unit': 'G', 'group': 'other', 'label': 'Força G lateral'},
    {'id': 58, 'key': 'g_lon', 'wire': 'i16', 'scale': 100, 'unit': 'G', 'group': 'other', 'label': 'Força G longitudinal'},
    {'id': 59, 'key': 'session_state', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'other', 'label': 'Estado da sessão', 'enum': 'session_state'},
    {'id': 60, 'key': 'session_type', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'other', 'label': 'Tipo de sessão', 'enum': 'session_type'},
    {'id': 61, 'key': 'rev_lights_pct', 'wire': 'u8', 'scale': 2, 'unit': '%', 'group': 'engine', 'label': 'Luzes de giro do jogo (%)'},
    {'id': 62, 'key': 'suggested_gear', 'wire': 'i8', 'scale': 1, 'unit': '', 'group': 'vehicle', 'label': 'Marcha sugerida'},
    {'id': 63, 'key': 'engine_map', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'engine', 'label': 'Mapa de motor'},
    {'id': 64, 'key': 'brake_bias_pct', 'wire': 'u16', 'scale': 10, 'unit': '%', 'group': 'vehicle', 'label': 'Balanço de freio'},
    {'id': 65, 'key': 'air_temp_c', 'wire': 'i16', 'scale': 10, 'unit': '°C', 'group': 'other', 'label': 'Temperatura do ar'},
    {'id': 66, 'key': 'track_temp_c', 'wire': 'i16', 'scale': 10, 'unit': '°C', 'group': 'other', 'label': 'Temperatura da pista'},
    {'id': 67, 'key': 'sector', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'race', 'label': 'Setor atual'},
    # acrescentados no AuxDeck (caminhões: ETS2/ATS); IDs novos no fim, os anteriores não mudam
    {'id': 68, 'key': 'speed_limit_kmh', 'wire': 'u16', 'scale': 10, 'unit': 'km/h', 'group': 'vehicle', 'label': 'Limite de velocidade da via'},
    {'id': 69, 'key': 'cruise_control', 'wire': 'u8', 'scale': 1, 'unit': '', 'group': 'vehicle', 'label': 'Piloto automático ligado'},
    {'id': 70, 'key': 'cruise_speed_kmh', 'wire': 'u16', 'scale': 10, 'unit': 'km/h', 'group': 'vehicle', 'label': 'Velocidade do piloto automático'},
    {'id': 71, 'key': 'fuel_range_km', 'wire': 'u16', 'scale': 1, 'unit': 'km', 'group': 'fuel', 'label': 'Autonomia'},
]
FIELD_BY_KEY = {f['key']: f for f in FIELDS}
FIELD_COUNT = 72
STRINGS = [{'id': 0, 'key': 'car_name', 'max_len': 31, 'label': 'Nome do veículo'}, {'id': 1, 'key': 'track_name', 'max_len': 31, 'label': 'Nome da pista'}, {'id': 2, 'key': 'game_name', 'max_len': 31, 'label': 'Jogo'}, {'id': 3, 'key': 'cargo_name', 'max_len': 31, 'label': 'Carga'}]
ENUMS = {'flag': {'0': 'nenhuma', '1': 'verde', '2': 'amarela', '3': 'azul', '4': 'branca', '5': 'vermelha', '6': 'preta', '7': 'quadriculada', '8': 'laranja', '9': 'safety car', '10': 'penalidade'}, 'session_state': {'0': 'desconhecido', '1': 'menu', '2': 'pilotando', '3': 'pausado', '4': 'replay'}, 'session_type': {'0': 'desconhecido', '1': 'treino', '2': 'classificação', '3': 'corrida', '4': 'hotlap', '5': 'time attack'}}
LIMITS = {'max_widgets': 64, 'max_conditions': 128, 'max_rules': 128, 'max_strings_bytes': 2048, 'max_params_bytes': 2048, 'max_text_len': 40, 'max_segments': 24, 'max_binary_bytes': 16384, 'max_json_bytes': 262144, 'slots': 8}
WIDGET_TYPES = {'rect': 1, 'text': 2, 'value': 3, 'bar': 4, 'shiftlight': 5, 'gauge': 6}
OPS = {'<': 0, '<=': 1, '>': 2, '>=': 3, '==': 4, '!=': 5, 'available': 6, 'unavailable': 7}
VALUE_MODES = {'abs': 0, 'pct_rpm_max': 1, 'pct_rpm_shift': 2}
ALIGN = {'left': 0, 'center': 1, 'right': 2}
ORIENTATION = {'landscape': 0, 'portrait': 1, 'landscape_flipped': 2, 'portrait_flipped': 3}
VALUE_FORMATS = {'number': 0, 'laptime': 1, 'delta': 2, 'gear': 3, 'clock': 4}
BAR_DIRECTIONS = {'ltr': 0, 'rtl': 1, 'btt': 2, 'ttb': 3, 'center': 4}
SHIFT_DIRECTIONS = {'ltr': 0, 'rtl': 1, 'center': 2}
SHIFT_MODES = {'auto': 0, 'manual': 1}
SEGMENT_SHAPES = {'rect': 0, 'circle': 1, 'round': 2}
RECT_SHAPES = {'rect': 0, 'round': 1, 'circle': 2}
GAUGE_STYLES = {'arc': 0, 'needle': 1, 'segments': 2}
RULE_FLAGS = {'set_color': 1, 'set_background': 2, 'clear_background': 4}
WIDGET_FLAGS = {'has_background': 1, 'has_border': 2}
BINARY = {'magic': 'SLLY', 'header_size': 32, 'widget_size': 48, 'condition_size': 8, 'rule_size': 8}
FONTS = [{'id': 0, 'key': 'sans14', 'label': 'Texto 14 px', 'ttf': 'DejaVuSans-Bold.ttf', 'px': 14, 'charset': 'text'}, {'id': 1, 'key': 'sans18', 'label': 'Texto 18 px', 'ttf': 'DejaVuSans-Bold.ttf', 'px': 18, 'charset': 'text'}, {'id': 2, 'key': 'sans24', 'label': 'Texto 24 px', 'ttf': 'DejaVuSans-Bold.ttf', 'px': 24, 'charset': 'text'}, {'id': 3, 'key': 'sans32', 'label': 'Texto 32 px', 'ttf': 'DejaVuSansCondensed-Bold.ttf', 'px': 32, 'charset': 'text'}, {'id': 4, 'key': 'num48', 'label': 'Números 48 px', 'ttf': 'DejaVuSansCondensed-Bold.ttf', 'px': 48, 'charset': 'numeric'}, {'id': 5, 'key': 'num64', 'label': 'Números 64 px', 'ttf': 'DejaVuSansCondensed-Bold.ttf', 'px': 64, 'charset': 'numeric'}, {'id': 6, 'key': 'num96', 'label': 'Números 96 px', 'ttf': 'DejaVuSansCondensed-Bold.ttf', 'px': 96, 'charset': 'numeric'}, {'id': 7, 'key': 'num140', 'label': 'Marcha 140 px', 'ttf': 'DejaVuSansCondensed-Bold.ttf', 'px': 140, 'charset': 'gear'}]
CHARSETS = {'text': 'ASCII 32-126 + °ÀÁÂÃÇÉÊÍÓÔÕÚàáâãçéêíóôõú', 'numeric': ' 0123456789+-.:,%/RN', 'gear': ' 0123456789RN-'}
MESSAGES = {'HELLO': 1, 'PING': 2, 'TELEMETRY': 16, 'INFO_STRING': 17, 'LAYOUT_BEGIN': 32, 'LAYOUT_CHUNK': 33, 'LAYOUT_END': 34, 'LAYOUT_SELECT': 35, 'LAYOUT_DELETE': 36, 'SET_BRIGHTNESS': 48, 'GET_STATUS': 49, 'TOUCH_CALIBRATE': 50, 'REBOOT': 51, 'SET_BAUD': 52, 'HELLO_ACK': 129, 'PONG': 130, 'LAYOUT_ACK': 160, 'STATUS': 177, 'LOG': 224, 'ERROR': 238}
MAX_PAYLOAD = 512
LAYOUT_CHUNK = 192
BAUD_DEFAULT = 115200
BAUD_SUPPORTED = [115200, 230400, 460800, 921600]
TIMEOUTS_MS = {'telemetry_stale': 1000, 'link_lost': 3000, 'host_ping_interval': 500, 'host_pong_timeout': 2500, 'layout_ack_timeout': 1500}
CAPS = {'touch': 1, 'littlefs': 2, 'sdcard': 4, 'leds': 8, 'wifi': 16}
LAYOUT_STATUS = {'ok': 0, 'bad_size': 1, 'bad_crc': 2, 'bad_offset': 3, 'invalid_layout': 4, 'fs_error': 5, 'busy': 6, 'bad_slot': 7}
