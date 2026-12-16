STC_TEMP_C = 25.0
NOCT_IRRADIANCE_W_M2 = 800.0
NOCT_AMBIENT_C = 20.0


def cell_temperature(ambient_c: float, noct_c: float, irradiance_w_m2: float = 1000.0) -> float:
    # NOCT model, assumes open-rack mounting
    if irradiance_w_m2 < 0:
        raise ValueError("irradiance_w_m2 cannot be negative")
    rise = (noct_c - NOCT_AMBIENT_C) / NOCT_IRRADIANCE_W_M2 * irradiance_w_m2
    return ambient_c + rise


def at_temperature(value_stc: float, coeff_pct_per_c: float, cell_temp_c: float) -> float:
    return value_stc * (1.0 + coeff_pct_per_c / 100.0 * (cell_temp_c - STC_TEMP_C))
