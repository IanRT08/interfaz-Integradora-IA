# INEGI-ARPTP // Enrutamiento Censal de Frentes de Manzana con Penalización por Giros y Poda por Dominancia

**INEGI-ARPTP** (*Asymmetric Rural/Urban Postman Tour Problem with Turn Penalties and Time Windows*) es un motor algorítmico de búsqueda en espacio de estados y estación de trabajo cartográfica interactiva para planificar y analizar rutas óptimas de barrido censal sobre **Áreas Geoestadísticas Básicas (AGEB)** y **Unidades Primarias de Muestreo (UPM)**.

El sistema modela una red vial urbana como un **multigrafo dirigido** $G = (V, E, R)$ donde un entrevistador parte de un punto de control $v_{\text{ini}}$, recorre obligatoriamente un conjunto de $k = |R|$ **frentes de manzana** en sentido horario respetando calles cerradas, privadas con retorno forzoso de $180^\circ$, riesgo vial $\rho(e)$ y una jornada operativa máxima $T_{\max}$, y regresa al punto de cierre $v_{\text{fin}}$.

---

## 1. Arquitectura Desacoplada de 3 Capas

El repositorio separa estrictamente los datos de entrada, el motor matemático de búsqueda y la interfaz gráfica:

```text
inegi-arptp/
├── backend/
│   ├── io_scenarios/        # Capa 1: Esquema JSON, validador y 4 escenarios con semilla fija
│   ├── solver_core/         # Capa 2: Multigrafo, Floyd-Warshall, heurística h_INEGI y 4 algoritmos
│   ├── metrics.py           # Reloj monotónico perf_counter_ns(), estadísticas de ruta y b*
│   ├── benchmark.py         # Suite experimental reproducible (R=30 repeticiones, 300 DPI IEEE)
│   └── api.py               # Transporte HTTP REST (FastAPI) desacoplado
├── ui_visualizer/           # Capa 3: Estación cartográfica SIG (React + TypeScript + Vite + Tailwind)
├── tests/                   # Batería automatizada pytest (optimalidad, consistencia, infactibilidad)
├── outputs/                 # Tablas estadísticas (results_summary.md) y Figura 3 (fig3_escalamiento.png)
├── api/index.py             # Punto de entrada Serverless para despliegue en Vercel
├── vercel.json              # Configuración unificada Frontend + API Python en Vercel
└── requirements.txt         # Dependencias de producción para el servidor API
```

* **`io_scenarios` no importa nada de `solver_core`** ni de la interfaz.
* **`solver_core` mide tiempos puros de CPU** con `time.perf_counter_ns()`, separando preprocesamiento (`t_pre_ms`) de búsqueda (`t_busq_ms`). Cuando `record_trace=False`, no instancia objetos de traza para no contaminar los *benchmarks*.
* **`ui_visualizer` consume únicamente DTOs JSON** ya calculados y reproduce el `trace_log` con su propio reloj de animación en pantalla.

---

## 2. Formulación Matemática y Algoritmos

### Estado y Transiciones
Cada estado de búsqueda es una tupla $s = (v, d_{\text{in}}, M)$ acompañada del costo acumulado $g(s)$ y del tiempo operativo transcurrido $\tau(s)$:
* $v \in V$: intersección actual.
* $d_{\text{in}} \in \{\text{N}, \text{E}, \text{S}, \text{O}, \bot\}$: rumbo de llegada ($\bot$ en el estado raíz).
* $M \in \{0, \dots, 2^k - 1\}$: máscara de bits (`1 << idx`) de los frentes obligatorios ya censados.

Al transitar un arco $e = (v \to u)$ con indicador de censado $I_{\text{censar}} \in \{0, 1\}$:

$$c(s, e, s') = w_d \cdot d(e) + w_s \cdot t_{\text{serv}}(e)\cdot I_{\text{censar}} + w_g \cdot \phi_{\text{giro}}(d_{\text{in}}, \theta(e)) + w_r \cdot \rho(e)$$

con $\phi_{\text{giro}} = 0$ (recto o $d_{\text{in}} = \bot$), $10.0$ (giro $90^\circ$) y $25.0$ (retorno $180^\circ$). El reloj operativo físico avanza de forma independiente a los pesos:

$$\Delta\tau = \frac{d(e)}{v_{\text{cam}}} + t_{\text{serv}}(e)\cdot I_{\text{censar}} + t_{\text{cruce}}(d_{\text{in}}, \theta(e)), \qquad \tau(s') \le T_{\max}$$

### Heurística Consistente y Poda por Dominancia
Sobre el grafo auxiliar no dirigido $G_{\text{und}}$ precalculado con **Floyd-Warshall** $O(|V|^3)$, `AStar_INEGI_Dom` evalúa:

$$h_{\text{INEGI}}(s) = h_{\text{serv}}(M) + h_{\text{conn}}(v, M) + h_{\text{giros}}(d_{\text{in}}, M)$$

1. **$h_{\text{serv}}(M)$:** costo lineal y de servicio inevitable de los frentes pendientes $R_{\text{pend}}(M) = R \setminus M$.
2. **$h_{\text{conn}}(v, M)$:** peso del árbol generador mínimo $\text{MST}(T(M))$ (vía **Prim**) sobre las componentes conexas de $R_{\text{pend}}(M)$ y el depósito, más el enlace desde $v$ a la terminal más cercana, memoizado en `mask_cache[M]`.
3. **$h_{\text{giros}}(d_{\text{in}}, M)$:** cota inferior de retornos forzosos en fondos de privada pendientes ($25 \cdot U$) más cambios mínimos de rumbo cardinal ($10 \cdot \max(0, n_{\text{dir}} - U)$).

Además aplica dos mecanismos exactos de reducción de espacio:
* **Dominancia por subconjuntos en cubetas `(v, d_in)` (`OpenDom` / `ClosedDom`):** un estado $s_1$ domina a $s_2$ ($s_1 \preceq s_2$) si y solo si `(M1 & M2) == M2` ($M_2 \subseteq M_1$), $g_1 \le g_2$ y $\tau_1 \le \tau_2$, con invalidación perezosa (`obsolete`) en el `MinHeap`.
* **Poda temprana temporal:** descarta estados con $\tau' + \tau_{\text{lb,rest}}(s') > T_{\max}$.

### Algoritmos Comparados Bajo la Misma Interfaz
| Identificador | Función de Evaluación | Dominancia | Optimalidad |
| :--- | :--- | :--- | :---: |
| `ucs` | $f(n) = g(n)$ | Exacta en $(v, d_{\text{in}}, M)$ | Sí |
| `greedy` | $f(n) = h_{\text{INEGI}}(n)$ (desempate por $g$) | Exacta en $(v, d_{\text{in}}, M)$ | No |
| `astar_base` | $f(n) = g(n) + h_{\text{serv}}(M)$ | Exacta en $(v, d_{\text{in}}, M)$ | Sí |
| `astar_inegi_dom` | $f(n) = g(n) + h_{\text{INEGI}}(n)$ | Subconjuntos en $(v, d_{\text{in}})$ + $\tau_{\text{lb,rest}}$ | **Sí** |

---

## 3. Escenarios Incluidos y Perfiles Operativos

* **Escenarios reproducibles (`backend/io_scenarios/*.json`):**
  1. `nivel1_ageb_regular`: cuadrícula $4\times 4$ ($|V|=16$), $k=5$ frentes en sentido horario, $0$ bloqueos, $T_{\max}=72.7\text{ min}$.
  2. `nivel2_ageb_upm`: red $6\times 5 + 2$ privadas ($|V|=32$), $k=10$ frentes en UPM dispersas, $2$ bloqueos viales, $T_{\max}=98.0\text{ min}$.
  3. `nivel3_ageb_denso`: red $8\times 7 + 3$ privadas ($|V|=59$), $k=15$ frentes, $4$ bloqueos, avenidas de alto riesgo con carriles laterales paralelos, $T_{\max}=145.7\text{ min}$.
  4. `control_infactible`: instancia de control con frente obligatorio bloqueado y ventana $T_{\max}=20.9\text{ min}$ insuficiente (`SIN_SOLUCION`).
* **Perfiles de peso predefinidos:**
  * `rapida`: $(w_d=1.0,\ w_s=1.0,\ w_g=0.05,\ w_r=0.10)$
  * `menos_vueltas`: $(w_d=0.4,\ w_s=0.5,\ w_g=1.00,\ w_r=0.20)$
  * `resguardo`: $(w_d=0.5,\ w_s=0.5,\ w_g=0.60,\ w_r=1.00)$

---

## 4. Instalación y Ejecución Local

### Requisitos
* **Python 3.11+**
* **Node.js 20+** y `npm`

### 1) Instalar dependencias
```bash
# Dependencias del servidor API y pruebas
pip install -r requirements.txt pytest matplotlib

# Dependencias del visualizador web
npm --prefix ui_visualizer install
```

### 2) Ejecutar pruebas automatizadas (`pytest`)
```bash
pytest -v
```

### 3) Levantar la estación de trabajo completa (2 terminales)
```bash
# Terminal 1 — Servidor FastAPI en http://127.0.0.1:8000
python -m uvicorn api:app --app-dir backend --host 127.0.0.1 --port 8000

# Terminal 2 — Interfaz Cartográfica en http://127.0.0.1:5173
npm --prefix ui_visualizer run dev
```
Abre `http://127.0.0.1:5173` en el navegador.

### 4) Reproducir el benchmark estadístico ($R=30$ corridas)
```bash
python backend/benchmark.py --reps 30 --timeout 30
```
Genera `outputs/results_summary.md` (Tablas III, IV y V con media $\pm$ desviación estándar) y `outputs/fig3_escalamiento.png` (300 DPI).

---

## 5. Despliegue en Vercel

El repositorio incluye `vercel.json`, `api/index.py` y `requirements.txt` listos para desplegar tanto el frontend estático (`ui_visualizer/dist`) como las funciones Serverless en Python (`/api/*`) en un mismo proyecto de Vercel:

1. Importa el repositorio en Vercel con **Root Directory** en la raíz del proyecto (`./`).
2. Vercel detectará `vercel.json` automáticamente (`buildCommand`, `outputDirectory` y reescritura de `/api/*` hacia `api/index.py`).
3. Pulsa **Deploy**.
