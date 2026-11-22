from energyopt.lib.ha import HAAdapter


class FakeApp:
    def __init__(self, states=None):
        self.states = states or {}
        self.calls = []
        self.logs = []

    def get_state(self, entity_id, **kwargs):
        return self.states.get(entity_id)

    def call_service(self, service, **data):
        self.calls.append((service, data))

    def log(self, msg):
        self.logs.append(msg)


def test_get_float_parses_and_handles_unavailable():
    app = FakeApp({"sensor.a": "4733", "sensor.b": "unavailable", "sensor.c": None})
    ha = HAAdapter(app)
    assert ha.get_float("sensor.a") == 4733.0
    assert ha.get_float("sensor.b", default=0.0) == 0.0
    assert ha.get_float("sensor.c", default=-1.0) == -1.0


def test_dry_run_blocks_service_calls():
    app = FakeApp()
    ha = HAAdapter(app, dry_run=True)
    ha.turn_on("switch.filter_pump")
    assert app.calls == []
    assert any("dry_run" in m for m in app.logs)


def test_live_mode_calls_service():
    app = FakeApp()
    ha = HAAdapter(app, dry_run=False)
    ha.select_option("select.ulf_mansson_op_mode", "smart")
    ha.set_number("number.relay_switch_quinto_relay_1_load_power", 5)
    assert app.calls[0] == ("select/select_option", {
        "entity_id": "select.ulf_mansson_op_mode", "option": "smart"})
    assert app.calls[1][0] == "number/set_value"


def test_is_on():
    app = FakeApp({"switch.x": "on", "switch.y": "off"})
    ha = HAAdapter(app)
    assert ha.is_on("switch.x")
    assert not ha.is_on("switch.y")


def test_climate_setters_call_right_services():
    app = FakeApp()
    ha = HAAdapter(app, dry_run=False)
    ha.set_temperature("climate.sovrum", 13)
    ha.set_hvac_mode("climate.sovrum", "heat")
    assert app.calls[0] == ("climate/set_temperature", {
        "entity_id": "climate.sovrum", "temperature": 13})
    assert app.calls[1] == ("climate/set_hvac_mode", {
        "entity_id": "climate.sovrum", "hvac_mode": "heat"})


def test_climate_setters_respect_dry_run():
    app = FakeApp()
    ha = HAAdapter(app, dry_run=True)
    ha.set_temperature("climate.sovrum", 17)
    assert app.calls == []
    assert any("dry_run" in m for m in app.logs)
