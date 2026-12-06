# Resultados Experimentales — INEGI-ARPTP

Evaluación reproducible de los cuatro algoritmos de búsqueda bajo la formulación de enrutamiento censal de frentes de manzana con penalización por giros, ventana operativa $T_{\max}$ y poda por dominancia en máscaras de bits.

## 1. Entorno de Hardware y Software

| Parámetro | Especificación |
| :--- | :--- |
| **Sistema Operativo** | Windows 11 (10.0.26300) |
| **Arquitectura** | AMD64 |
| **Procesador (CPU)** | AMD Ryzen 5 7520U with Radeon Graphics (8 hilos lógicos) |
| **Memoria RAM** | 7.2 GB |
| **Intérprete Python** | `CPython 3.14.2 (C:\Python314\python.exe)` |
| **Matplotlib** | `3.11.2` |
| **Protocolo estadístico** | $R = 30$ repeticiones medidas + 1 *warm-up* descartado por celda; `record_trace=False`; reloj `time.perf_counter_ns()`; timeout = 30 s |
| **Tiempo total de suite** | 1713.9 s |

## 2. Tabla III — Desempeño Algorítmico por Escenario (perfil `menos_vueltas`)

Comparación directa de costo $C$, tiempo de preprocesamiento $T_{\text{pre}}$, tiempo de búsqueda $T_{\text{busq}}$, nodos expandidos $N_{\text{exp}}$, generados $N_{\text{gen}}$, podados por dominancia $N_{\text{dom}}$, podados por tiempo $N_{\text{tim}}$, tamaño máximo de frontera `OpenMax`, tasa de aciertos en `mask_cache` y factor de ramificación efectivo $b^*$ (media $\pm$ desv. est. en $R=30$).

| Escenario | Algoritmo | Estado | Costo $C$ | $T_{\text{pre}}$ [ms] | $T_{\text{busq}}$ [ms] | $N_{\text{exp}}$ | $N_{\text{gen}}$ | $N_{\text{dom}}$ | $N_{\text{tim}}$ | OpenMax | Cache Hit | $b^*$ |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `nivel1_ageb_regular` | UCS | `SOLUCION` | 268.38 | 1.21 ± 0.21 | 1.89 ± 0.38 | 280 | 898 | 396 | 0 | 224 | — | 2.3323 |
| `nivel1_ageb_regular` | Greedy ($h_{\text{INEGI}}$) | `SOLUCION` | 378.74 | 1.21 ± 0.18 | 0.40 ± 0.10 | 9 | 29 | 2 | 0 | 19 | 71.4% | 1.0261 |
| `nivel1_ageb_regular` | A* Base ($h_{\text{serv}}$) | `SOLUCION` | 268.38 | 1.10 ± 0.12 | 0.26 ± 0.06 | 29 | 94 | 4 | 0 | 62 | — | 1.4764 |
| `nivel1_ageb_regular` | A*-INEGI-Dom | `SOLUCION` | 268.38 | 1.13 ± 0.17 | 0.40 ± 0.08 | 9 | 28 | 2 | 0 | 18 | 66.7% | 1.1171 |
| `nivel2_ageb_upm` | UCS | `SOLUCION` | 1264.52 | 6.72 ± 1.01 | 232.44 ± 21.59 | 24,326 | 80,305 | 55,242 | 0 | 2,626 | — | 1.4059 |
| `nivel2_ageb_upm` | Greedy ($h_{\text{INEGI}}$) | `SOLUCION` | 1382.06 | 7.22 ± 0.94 | 1.56 ± 0.32 | 36 | 110 | 18 | 0 | 57 | 83.9% | 1.0168 |
| `nivel2_ageb_upm` | A* Base ($h_{\text{serv}}$) | `SOLUCION` | 1264.52 | 7.07 ± 0.85 | 227.36 ± 20.17 | 20,025 | 66,183 | 43,785 | 0 | 3,301 | — | 1.3943 |
| `nivel2_ageb_upm` | A*-INEGI-Dom | `SOLUCION` | 1264.52 | 7.10 ± 0.56 | 59.81 ± 3.86 | 1,462 | 4,878 | 2,183 | 0 | 1,234 | 93.4% | 1.2432 |
| `nivel3_ageb_denso` | UCS | `TIMEOUT` | — | 24.41 ± 0.00 | > 30,000 (TO) | 1,151,616 | 4,549,766 | 3,081,740 | 0 | 316,422 | — | — |
| `nivel3_ageb_denso` | Greedy ($h_{\text{INEGI}}$) | `TIMEOUT` | — | 25.56 ± 0.00 | > 30,000 (TO) | 1,903,488 | 7,449,070 | 5,269,768 | 270,696 | 5,267 | 100.0% | — |
| `nivel3_ageb_denso` | A* Base ($h_{\text{serv}}$) | `TIMEOUT` | — | 23.87 ± 0.00 | > 30,000 (TO) | 1,095,552 | 4,334,031 | 2,837,705 | 0 | 400,796 | — | — |
| `nivel3_ageb_denso` | A*-INEGI-Dom | `SOLUCION` | 1976.76 | 29.32 ± 5.22 | 3485.21 ± 389.06 | 17,260 | 73,436 | 36,248 | 526 | 19,404 | 97.4% | 1.2231 |
| `control_infactible` | UCS | `SIN_SOLUCION` | — | 1.07 ± 0.25 | 1.44 ± 0.28 | 211 | 610 | 258 | 142 | 51 | — | — |
| `control_infactible` | Greedy ($h_{\text{INEGI}}$) | `SIN_SOLUCION` | — | 0.96 ± 0.25 | 3.40 ± 0.69 | 245 | 721 | 306 | 171 | 27 | 94.8% | — |
| `control_infactible` | A* Base ($h_{\text{serv}}$) | `SIN_SOLUCION` | — | 0.94 ± 0.24 | 1.38 ± 0.36 | 211 | 610 | 258 | 142 | 43 | — | — |
| `control_infactible` | A*-INEGI-Dom | `SIN_SOLUCION` | — | 0.99 ± 0.18 | 0.10 ± 0.03 | 0 | 0 | 0 | 1 | 0 | 0.0% | — |

## 3. Tabla IV — Sensibilidad Multiobjetivo por Perfil de Pesos (`A*-INEGI-Dom`)

Efecto de los tres perfiles operativos predefinidos (`rapida`, `menos_vueltas`, `resguardo`) sobre la geometría física y operativa de la ruta óptima: distancia recorrida, conteo de giros de $90^\circ$, retornos de $180^\circ$, riesgo vial acumulado $\sum \rho(e)$ y reloj operativo $\tau$ frente a $T_{\max}$.

| Escenario | Perfil | Costo $C^*$ | Distancia [m] | Giros $90^\circ$ | Retornos $180^\circ$ | Giros Totales | Riesgo $\sum \rho$ | $\tau$ [min] | $T_{\max}$ [min] | $T_{\text{busq}}$ [ms] | $N_{\text{exp}}$ |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `nivel1_ageb_regular` | `rapida` | 518.24 | 484.0 | 3 | 1 | 4 | 26.9 | 36.30 | 72.7 | 0.52 ± 0.13 | 8 |
| `nivel1_ageb_regular` | `menos_vueltas` | 268.38 | 484.0 | 3 | 1 | 4 | 26.9 | 36.30 | 72.7 | 0.40 ± 0.08 | 9 |
| `nivel1_ageb_regular` | `resguardo` | 316.30 | 484.0 | 3 | 1 | 4 | 26.9 | 36.30 | 72.7 | 0.68 ± 0.19 | 10 |
| `nivel2_ageb_upm` | `rapida` | 2688.22 | 2618.0 | 13 | 2 | 15 | 78.2 | 92.61 | 98.0 | 29.37 ± 2.02 | 809 |
| `nivel2_ageb_upm` | `menos_vueltas` | 1264.52 | 2700.0 | 9 | 2 | 11 | 89.1 | 93.30 | 98.0 | 59.81 ± 3.86 | 1,462 |
| `nivel2_ageb_upm` | `resguardo` | 1521.90 | 2618.0 | 13 | 2 | 15 | 78.2 | 92.61 | 98.0 | 43.76 ± 7.24 | 1,056 |
| `nivel3_ageb_denso` | `rapida` | 4239.05 | 4090.0 | 16 | 3 | 19 | 549.0 | 143.18 | 145.7 | 701.97 ± 31.25 | 7,663 |
| `nivel3_ageb_denso` | `menos_vueltas` | 1976.76 | 4129.4 | 14 | 3 | 17 | 344.0 | 143.51 | 145.7 | 3485.21 ± 389.06 | 17,260 |
| `nivel3_ageb_denso` | `resguardo` | 2576.90 | 4116.0 | 16 | 3 | 19 | 336.7 | 143.53 | 145.7 | 869.99 ± 34.50 | 7,570 |

## 4. Tabla V — Estudio de Escalamiento en $k \in \{4,6,8,10,12,14,16,18,20\}$

Crecimiento de $N_{\text{exp}}$ y $T_{\text{busq}}$ ($\mu \pm \sigma$, $R=30$) sobre la red urbana con subconjuntos anidados de frentes requeridos ($R_{k_1} \subset R_{k_2}$) y perfil `menos_vueltas` (véase `outputs/fig3_escalamiento.png`).

| $k$ | UCS $N_{\text{exp}}$ | UCS $T_{\text{busq}}$ [ms] | Greedy $N_{\text{exp}}$ | Greedy $T_{\text{busq}}$ [ms] | A* Base $N_{\text{exp}}$ | A* Base $T_{\text{busq}}$ [ms] | A*-INEGI-Dom $N_{\text{exp}}$ | A*-INEGI-Dom $T_{\text{busq}}$ [ms] | Speedup Base / Dom |
| --: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 65 | 0.74 ± 0.12 | 4 | 0.28 ± 0.11 | 4 | 0.11 ± 0.03 | 4 | 0.35 ± 0.09 | 0.3× |
| 6 | 2,364 | 24.27 ± 3.58 | 14 | 0.64 ± 0.15 | 144 | 1.77 ± 0.40 | 37 | 1.70 ± 0.27 | 1.0× |
| 8 | 21,405 | 271.72 ± 10.90 | 40 | 1.42 ± 0.27 | 4,420 | 59.79 ± 18.22 | 347 | 16.28 ± 0.83 | 3.7× |
| 10 | 41,176 | 649.49 ± 20.58 | 37 | 2.09 ± 1.17 | 2,513 | 35.43 ± 6.04 | 202 | 11.44 ± 0.71 | 3.1× |
| 12 | 224,557 | 4128.27 ± 353.85 | 24 | 1.69 ± 0.29 | 9,925 | 169.46 ± 13.78 | 993 | 82.23 ± 5.00 | 2.1× |
| 14 | 530,539 | 12579.90 ± 912.16 | 23 | 1.98 ± 0.80 | 3,356 | 66.58 ± 26.74 | 455 | 48.39 ± 1.88 | 1.4× |
| 16 | ≥ 1,067,712 (TO) | > 30,000 | 27 | 2.15 ± 0.45 | 14,129 | 294.86 ± 19.83 | 2,142 | 391.36 ± 34.26 | 0.8× |
| 18 | ≥ 1,067,712 (TO) | > 30,000 | 32 | 2.38 ± 0.39 | 114,078 | 2420.59 ± 140.76 | 17,107 | 14156.16 ± 1866.86 | 0.2× |
| 20 | ≥ 1,067,712 (TO) | > 30,000 | 30 | 2.83 ± 0.79 | 46,136 | 1072.33 ± 114.19 | 6,677 | 2378.46 ± 554.24 | 0.5× |
