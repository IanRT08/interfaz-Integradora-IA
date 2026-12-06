"""Modelo matemático base de INEGI-ARPTP.

Contiene:
  * Codificación de rumbos theta ∈ {N, E, S, O} y el rumbo nulo BOT (inicio).
  * Penalización por giro phi_giro(d_in, theta) y tiempo de cruce t_cruce(d_in, theta).
  * Perfiles de pesos (w_d, w_s, w_g, w_r).

Convenciones de unidades:
  d(e)      metros
  t_serv(e) minutos
  rho(e)    puntos de riesgo vial (escala equivalente a metros)
  v_cam     metros / minuto
  tau       minutos (reloj operativo)
"""
from __future__ import annotations

from dataclasses import dataclass

# --- Rumbos -----------------------------------------------------------------
N, E, S, O = 0, 1, 2, 3
BOT = 4  # rumbo indefinido: estado inicial, todavía no se ha recorrido arco
DIRS = ("N", "E", "S", "O")
DIR_INDEX = {"N": N, "E": E, "S": S, "O": O}
DIR_NAMES = ("N", "E", "S", "O", "BOT")


def opposite(d: int) -> int:
    return (d + 2) % 4


# --- Penalización por giro (adimensional, entra al costo ponderado) ---------
PHI_RECTO = 0.0
PHI_GIRO_90 = 10.0
PHI_RETORNO_180 = 25.0
PHI_MIN = 10.0  # mínima penalización de un cambio de rumbo


class TurnKind:
    NONE = 0  # BOT o mismo rumbo
    TURN_90 = 1
    UTURN_180 = 2


def turn_kind(d_in: int, theta: int) -> int:
    if d_in == BOT or d_in == theta:
        return TurnKind.NONE
    if theta == opposite(d_in):
        return TurnKind.UTURN_180
    return TurnKind.TURN_90


def phi_giro(d_in: int, theta: int) -> float:
    """phi_giro = 0 si d_in == BOT o d_in == theta; 10 giro 90°; 25 retorno 180°."""
    k = turn_kind(d_in, theta)
    if k == TurnKind.NONE:
        return PHI_RECTO
    if k == TurnKind.UTURN_180:
        return PHI_RETORNO_180
    return PHI_GIRO_90


# Tabla precalculada PHI_TABLE[d_in][theta]
PHI_TABLE = tuple(tuple(phi_giro(di, th) for th in range(4)) for di in range(5))
TURN_TABLE = tuple(tuple(turn_kind(di, th) for th in range(4)) for di in range(5))


@dataclass(frozen=True, slots=True)
class CrossingTimes:
    """Tiempos de cruce de intersección (minutos), independientes de los pesos."""

    recto: float = 0.10
    giro90: float = 0.20
    retorno180: float = 0.35

    def __post_init__(self) -> None:
        if min(self.recto, self.giro90, self.retorno180) < 0:
            raise ValueError("t_cruce no puede ser negativo")
        if self.giro90 > self.retorno180:
            # Requerido para que la cota inferior de tiempo por giros sea válida.
            raise ValueError("t_cruce: se requiere giro90 <= retorno180")

    def t_cruce(self, d_in: int, theta: int) -> float:
        if d_in == BOT:
            return 0.0
        k = turn_kind(d_in, theta)
        if k == TurnKind.NONE:
            return self.recto
        if k == TurnKind.UTURN_180:
            return self.retorno180
        return self.giro90

    def table(self) -> tuple[tuple[float, ...], ...]:
        return tuple(tuple(self.t_cruce(di, th) for th in range(4)) for di in range(5))


# --- Perfiles de peso -------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Weights:
    w_d: float
    w_s: float
    w_g: float
    w_r: float
    name: str = "custom"

    def __post_init__(self) -> None:
        if min(self.w_d, self.w_s, self.w_g, self.w_r) < 0:
            raise ValueError("Los pesos deben ser no negativos")
        if self.w_d <= 0:
            # Garantiza costo estrictamente positivo por arco (terminación de UCS).
            raise ValueError("w_d debe ser estrictamente positivo")


PROFILES: dict[str, Weights] = {
    "rapida": Weights(w_d=1.0, w_s=1.0, w_g=0.05, w_r=0.1, name="rapida"),
    "menos_vueltas": Weights(w_d=0.4, w_s=0.5, w_g=1.0, w_r=0.2, name="menos_vueltas"),
    "resguardo": Weights(w_d=0.5, w_s=0.5, w_g=0.6, w_r=1.0, name="resguardo"),
}


def get_profile(profile: str | Weights) -> Weights:
    if isinstance(profile, Weights):
        return profile
    try:
        return PROFILES[profile]
    except KeyError as exc:
        raise KeyError(f"Perfil desconocido '{profile}'. Opciones: {sorted(PROFILES)}") from exc


def step_cost(w: Weights, d: float, t_serv: float, censar: bool, d_in: int, theta: int, rho: float) -> float:
    """c = w_d*d(e) + w_s*t_serv(e)*I_censar + w_g*phi_giro(d_in, theta(e)) + w_r*rho(e)."""
    return (
        w.w_d * d
        + (w.w_s * t_serv if censar else 0.0)
        + w.w_g * PHI_TABLE[d_in][theta]
        + w.w_r * rho
    )


def step_time(v_cam: float, ct: CrossingTimes, d: float, t_serv: float, censar: bool, d_in: int, theta: int) -> float:
    """delta_tau = d(e)/v_cam + t_serv(e)*I_censar + t_cruce(d_in, theta(e))."""
    return d / v_cam + (t_serv if censar else 0.0) + ct.t_cruce(d_in, theta)
