# -*- coding: utf-8 -*-
"""
Structural Design — Conector local con ETABS
============================================
Abre la app en tu navegador (http://127.0.0.1:8765) conectada al ETABS
que tienes abierto en esta PC. Desde la app:

  * "Leer de ETABS": trae geometría, secciones, materiales, casos,
    combinaciones, fuerzas internas y los resultados del diseño de
    concreto de ETABS (si ya lo corriste).
  * "Enviar armado a ETABS" (Cuadro de columnas): escribe el refuerzo
    elegido en las secciones de columna de ETABS para que las verifique.

Requisitos: Windows, ETABS abierto, Python 3 y comtypes (INICIAR.bat
los instala). Solo escucha en esta PC (127.0.0.1): nadie de la red
puede conectarse.
"""
import json
import os
import sys
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

PUERTO = 8765
# Sitios web que pueden conectarse a este conector (además de 127.0.0.1).
# Se leen de "sitio_web.txt" (una dirección por línea), junto a este archivo.
def _origenes():
    f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sitio_web.txt")
    out = {"http://127.0.0.1:%d" % PUERTO, "http://localhost:%d" % PUERTO}
    try:
        for l in open(f, encoding="utf-8"):
            l = l.strip().rstrip("/")
            if l.startswith("https://"):
                out.add(l)
    except OSError:
        pass
    return out
CARPETA = os.path.dirname(os.path.abspath(__file__))
TONF_M = 12                      # eUnits.Tonf_m_C
ITEM_GRUPO = 2                   # eItemTypeElm.GroupElm
TIPO_CASO = {1: "LinStatic", 2: "NonlinStatic", 3: "Modal", 4: "LinRespSpec", 5: "LinModHist",
             6: "NonlinModHist", 7: "LinDirHist", 8: "NonlinDirHist", 9: "Moving", 10: "Buckling",
             11: "SteadyState", 12: "PowerSpectralDensity", 13: "LinStaticMultiStep", 14: "HyperStatic"}
TIPO_PATRON = {1: "dead", 2: "superdead", 3: "live", 4: "reducelive", 5: "quake", 6: "wind",
               7: "snow", 8: "other", 11: "rooflive"}

try:
    import comtypes.client
except ImportError:
    print("Falta comtypes. Ejecuta:  python -m pip install comtypes")
    input("Enter para cerrar...")
    sys.exit(1)


def res(r):
    """La API devuelve [salidas..., ret]; entrega solo las salidas."""
    if isinstance(r, (list, tuple)):
        return list(r[:-1])
    return []


def lst(x):
    return list(x) if x is not None else []


class Etabs:
    def __init__(self):
        self.sm = None

    def conectar(self):
        if self.sm is not None:
            try:
                self.sm.GetModelFilename()
                return self.sm
            except Exception:
                self.sm = None
        obj = None
        try:
            helper = comtypes.client.CreateObject("ETABSv1.Helper")
            helper = helper.QueryInterface(comtypes.gen.ETABSv1.cHelper)
            obj = helper.GetObject("CSI.ETABS.API.ETABSObject")
        except Exception:
            try:
                obj = comtypes.client.GetActiveObject("CSI.ETABS.API.ETABSObject")
            except Exception:
                obj = None
        if obj is None:
            raise RuntimeError("No encontré ETABS abierto en esta PC. Ábrelo con tu modelo y vuelve a intentar.")
        self.sm = obj.SapModel
        return self.sm

    # ------------------------------------------------------------------
    def estado(self):
        sm = self.conectar()
        try:
            ver = str(res(sm.GetVersion())[0])
        except Exception:
            ver = ""
        try:
            locked = bool(sm.GetModelIsLocked())
        except Exception:
            locked = None
        return {"ok": True, "archivo": os.path.basename(sm.GetModelFilename() or ""), "version": ver,
                "analizado": locked}

    # ------------------------------------------------------------------
    def leer(self):
        sm = self.conectar()
        prev = None
        try:
            prev = sm.GetPresentUnits()
        except Exception:
            pass
        sm.SetPresentUnits(TONF_M)
        try:
            return self._leer(sm)
        finally:
            if prev is not None:
                try:
                    sm.SetPresentUnits(prev)
                except Exception:
                    pass

    def _leer(self, sm):
        T = {"fr": {}, "sec": {}, "asg": {}, "pts": {}, "con": {}, "fcm": {}, "fy": None, "st": [],
             "pat": {}, "tabs": ["ETABS en vivo"], "ctype": {}, "pisos": [], "design": {"cols": {}, "beams": {}}}
        archivo = sm.GetModelFilename() or ""
        T["archivo"] = os.path.basename(archivo) or "Modelo ETABS"
        try:
            T["version"] = str(res(sm.GetVersion())[0])
        except Exception:
            T["version"] = ""

        # Pisos
        try:
            r = res(sm.Story.GetStories())
            nombres, elev = lst(r[1]), [float(z) for z in lst(r[2])]
            if elev:
                zmin = min(elev)
                T["pisos"] = sorted([{"n": n, "z": round(z, 3)} for n, z in zip(nombres, elev) if z > zmin + 1e-6],
                                    key=lambda p: p["z"])
        except Exception:
            pass

        # Materiales
        try:
            for m in lst(res(sm.PropMaterial.GetNameList())[1]):
                try:
                    tipo = int(res(sm.PropMaterial.GetMaterial(m))[0])
                except Exception:
                    continue
                try:
                    if tipo == 2:      # Concrete
                        T["fcm"][m] = round(float(res(sm.PropMaterial.GetOConcrete_1(m))[0]) / 10.0, 1)
                    elif tipo == 6 and T["fy"] is None:   # Rebar
                        T["fy"] = round(float(res(sm.PropMaterial.GetORebar_1(m))[0]) / 10.0)
                except Exception:
                    pass
        except Exception:
            pass

        # Secciones rectangulares
        try:
            for s in lst(res(sm.PropFrame.GetNameList())[1]):
                try:
                    r = res(sm.PropFrame.GetRectangle(s))
                    T["sec"][s] = {"mat": r[1], "h": round(float(r[2]), 4), "b": round(float(r[3]), 4)}
                except Exception:
                    pass
        except Exception:
            pass

        # Patrones y casos
        try:
            for p in lst(res(sm.LoadPatterns.GetNameList())[1]):
                try:
                    T["pat"][p] = TIPO_PATRON.get(int(res(sm.LoadPatterns.GetLoadType(p))[0]), "other")
                except Exception:
                    pass
        except Exception:
            pass
        casos, combos = [], []
        try:
            for c in lst(res(sm.LoadCases.GetNameList())[1]):
                try:
                    t = int(res(sm.LoadCases.GetTypeOAPI_1(c))[0])
                except Exception:
                    t = 0
                T["ctype"][c] = TIPO_CASO.get(t, "Other")
                if t != 3:
                    casos.append(c)
        except Exception:
            pass
        try:
            combos = lst(res(sm.RespCombo.GetNameList())[1])
            for c in combos:
                T["ctype"][c] = "Combination"
        except Exception:
            pass

        # Elementos
        r = res(sm.FrameObj.GetAllFrames())
        n = int(r[0])
        ids = []
        for i in range(n):
            nm = str(r[1][i])
            p1 = [round(float(r[6][i]), 4), round(float(r[7][i]), 4), round(float(r[8][i]), 4)]
            p2 = [round(float(r[9][i]), 4), round(float(r[10][i]), 4), round(float(r[11][i]), 4)]
            try:
                lab = str(res(sm.FrameObj.GetLabelFromName(nm))[0])
            except Exception:
                lab = nm
            T["pts"][nm + "_i"], T["pts"][nm + "_j"] = p1, p2
            T["con"][nm] = {"i": nm + "_i", "j": nm + "_j", "kind": "", "st": str(r[3][i]), "lab": lab,
                            "ang": round(float(r[12][i] or 0), 2)}
            T["asg"][nm] = str(r[2][i])
            ids.append(nm)

        # Fuerzas internas
        sm.Results.Setup.DeselectAllCasesAndCombosForOutput()
        for c in casos:
            try:
                sm.Results.Setup.SetCaseSelectedForOutput(c)
            except Exception:
                pass
        for c in combos:
            try:
                sm.Results.Setup.SetComboSelectedForOutput(c)
            except Exception:
                pass
        filas = None
        try:
            filas = res(sm.Results.FrameForce("All", ITEM_GRUPO))
            if not filas or int(filas[0]) == 0:
                filas = None
        except Exception:
            filas = None
        lotes = [filas] if filas else []
        if not lotes:
            for nm in ids:
                try:
                    q = res(sm.Results.FrameForce(nm, 0))
                    if q and int(q[0]) > 0:
                        lotes.append(q)
                except Exception:
                    pass
        sin_res = not lotes
        for q in lotes:
            for k in range(int(q[0])):
                obj = str(q[1][k])
                con = T["con"].get(obj)
                if con is None:
                    continue
                fr = T["fr"].setdefault(obj, {"id": obj, "lab": con["lab"], "st": con["st"], "t": "O", "raw": {}})
                caso, paso = str(q[5][k]), str(q[6][k] or "")
                if paso not in ("Max", "Min", ""):
                    paso = "%s %s" % (paso, q[7][k])
                fila = [round(float(q[2][k]), 4)] + [round(float(q[j][k]), 4) for j in range(8, 14)]
                fr["raw"].setdefault(caso, {}).setdefault(paso, []).append(fila)

        # Resultados del diseño de concreto de ETABS (si existen)
        self._diseno(sm, T, ids)
        T["sin_resultados"] = sin_res
        return T

    def _diseno(self, sm, T, ids):
        dc = sm.DesignConcrete
        for nm in ids:
            p1, p2 = T["pts"][nm + "_i"], T["pts"][nm + "_j"]
            vertical = abs(p1[0] - p2[0]) < 1e-3 and abs(p1[1] - p2[1]) < 1e-3
            try:
                if vertical:
                    r = res(dc.GetSummaryResultsColumn(nm))
                    if not r or int(r[0]) == 0:
                        continue
                    area, ratio = [float(v) for v in lst(r[5])], [float(v) for v in lst(r[6])]
                    k = max(range(len(area)), key=lambda i: (ratio[i], area[i]))
                    T["design"]["cols"][nm] = {
                        "opt": int(lst(r[2])[0]), "As": round(max(area) * 1e4, 2), "ratio": round(max(ratio), 3),
                        "combo": str(lst(r[4])[k]), "Av": round(max([float(v) for v in lst(r[8])] + [0]) * 1e4, 2),
                        "err": " ".join(str(e) for e in lst(r[11]) if e)}
                else:
                    r = res(dc.GetSummaryResultsBeam(nm))
                    if not r or int(r[0]) == 0:
                        continue
                    T["design"]["beams"][nm] = {
                        "top": round(max(float(v) for v in lst(r[4])) * 1e4, 2),
                        "bot": round(max(float(v) for v in lst(r[6])) * 1e4, 2),
                        "Av": round(max(float(v) for v in lst(r[8])) * 1e4, 2),
                        "err": " ".join(str(e) for e in lst(r[13]) if e)}
            except Exception:
                continue

    # ------------------------------------------------------------------
    def armado(self, datos):
        """Escribe el refuerzo de columnas en las secciones de ETABS."""
        sm = self.conectar()
        try:
            locked = bool(sm.GetModelIsLocked())
        except Exception:
            locked = False
        if locked and not datos.get("desbloquear"):
            return {"ok": False, "bloqueado": True,
                    "msg": "El modelo tiene resultados de análisis. Para cambiar secciones ETABS debe desbloquearlo y "
                           "esos resultados se borran (habrá que volver a correr el análisis)."}
        prev = None
        try:
            prev = sm.GetPresentUnits()
        except Exception:
            pass
        sm.SetPresentUnits(TONF_M)
        hechos, errores = [], []
        try:
            if locked:
                sm.SetModelIsLocked(False)
            barras = []
            for b in lst(res(sm.PropRebar.GetNameList())[1]):
                try:
                    q = res(sm.PropRebar.GetRebarProp(b))
                    barras.append((b, float(q[1])))
                except Exception:
                    pass
            if not barras:
                raise RuntimeError("El modelo no tiene barras de refuerzo definidas (Define > Reinforcing Bar Sizes).")

            def barra(d_cm):
                b, d = min(barras, key=lambda x: abs(x[1] - d_cm / 100.0))
                if abs(d - d_cm / 100.0) > 0.0016:
                    raise RuntimeError("No hay en ETABS una barra de Ø %.2f cm (la más cercana es %s)." % (d_cm, b))
                return b

            for t in datos.get("tipos", []):
                sec = t["sec"]
                try:
                    try:
                        g = res(sm.PropFrame.GetRebarColumn(sec))
                        mlong, mconf = g[0], g[1]
                    except Exception:
                        mats = [m for m in lst(res(sm.PropMaterial.GetNameList())[1])
                                if int(res(sm.PropMaterial.GetMaterial(m))[0]) == 6]
                        mlong = mconf = mats[0]
                    rot = bool(t.get("rot"))
                    r2, r3 = (t["nx"] + 2, t["ny"] + 2) if not rot else (t["ny"] + 2, t["nx"] + 2)
                    l2, l3 = (t["legsX"], t["legsY"]) if not rot else (t["legsY"], t["legsX"])
                    ret = sm.PropFrame.SetRebarColumn(sec, mlong, mconf, 1, 1, t["rec"] / 100.0, 0, int(r3), int(r2),
                                                      barra(t["db"]), barra(t["de"]), t["s"] / 100.0, int(l2), int(l3),
                                                      False)
                    if ret not in (0, None) and not (isinstance(ret, (list, tuple)) and ret[-1] == 0):
                        raise RuntimeError("ETABS rechazó el cambio (código %s)." % ret)
                    hechos.append(sec)
                except Exception as e:
                    errores.append("%s: %s" % (sec, e))
            try:
                sm.View.RefreshView(0, False)
            except Exception:
                pass
        finally:
            if prev is not None:
                try:
                    sm.SetPresentUnits(prev)
                except Exception:
                    pass
        return {"ok": not errores, "hechos": hechos, "errores": errores, "desbloqueado": locked}


ET = Etabs()
LOCK = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _cors(self):
        o = (self.headers.get("Origin") or "").rstrip("/")
        if o and o in _origenes():
            self.send_header("Access-Control-Allow-Origin", o)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Private-Network", "true")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Max-Age", "600")
        self.end_headers()

    def _json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self._cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _api(self, fn, *args):
        try:
            with LOCK:
                self._json(fn(*args))
        except Exception as e:
            traceback.print_exc()
            self._json({"ok": False, "msg": str(e)}, 500)

    def do_GET(self):
        ruta = self.path.split("?")[0]
        if ruta in ("/", "/index.html"):
            f = os.path.join(CARPETA, "index.html")
            if not os.path.exists(f):
                return self._json({"ok": False, "msg": "Falta index.html junto al conector."}, 404)
            data = open(f, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        elif ruta == "/api/estado":
            self._api(ET.estado)
        elif ruta == "/api/leer":
            o = (self.headers.get("Origin") or "").rstrip("/")
            if o and o not in _origenes():
                print("Bloqueado: %s quiso leer el modelo. Si es tu sitio, agrégalo a sitio_web.txt" % o)
                return self._json({"ok": False, "msg": "Origen no permitido"}, 403)
            print("Leyendo el modelo de ETABS...")
            self._api(ET.leer)
            print("Listo.")
        else:
            self._json({"ok": False, "msg": "No existe"}, 404)

    def do_POST(self):
        if self.path != "/api/armado":
            return self._json({"ok": False, "msg": "No existe"}, 404)
        if (self.headers.get("Origin") or "").rstrip("/") not in _origenes():
            return self._json({"ok": False, "msg": "Origen no permitido: agrega tu sitio en sitio_web.txt"}, 403)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            datos = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self._json({"ok": False, "msg": "JSON inválido"}, 400)
        print("Escribiendo armado en ETABS...")
        self._api(ET.armado, datos)


def main():
    try:
        srv = HTTPServer(("127.0.0.1", PUERTO), Handler)
    except OSError:
        print("El puerto %d ya está en uso: el conector ya está abierto. Abriendo el navegador..." % PUERTO)
        webbrowser.open("http://127.0.0.1:%d" % PUERTO)
        input("Enter para cerrar...")
        return
    url = "http://127.0.0.1:%d" % PUERTO
    print("Structural Design — conector ETABS")
    print("App:  %s" % url)
    print("Sitios web permitidos: %s" % ", ".join(sorted(o for o in _origenes() if o.startswith("https"))) or "(ninguno)")
    print("Deja esta ventana abierta mientras usas la app. Ctrl+C para salir.\n")
    webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
