import os
import json
import datetime
import urllib.request
import urllib.error
from pywebpush import webpush, WebPushException

DB = os.environ.get('FIREBASE_URL', 'https://romanacontrol-default-rtdb.firebaseio.com')
CR = datetime.timezone(datetime.timedelta(hours=-6))


def leer(ruta):
    with urllib.request.urlopen(f'{DB}/{ruta}.json', timeout=20) as r:
        return json.load(r)


def escribir(ruta, valor, metodo='PUT'):
    req = urllib.request.Request(f'{DB}/{ruta}.json', data=json.dumps(valor).encode(), method=metodo)
    urllib.request.urlopen(req, timeout=20).read()


def lista(x):
    if isinstance(x, list):
        return [v for v in x if v]
    if isinstance(x, dict):
        return list(x.values())
    return []


def texto_min(m):
    h, r = divmod(m, 60)
    if h and r:
        return f'{h} h {r} min'
    if h:
        return f'{h} h'
    return f'{r} min'


def main():
    ahora = datetime.datetime.now(CR)
    cfg = leer('lockers/config') or {}
    rec = cfg.get('recordatorio') or {}
    if rec.get('on') is False:
        print('Recordatorio apagado')
        return
    minutos = max(15, min(480, int(rec.get('min') or 90)))
    turnos = [t for t in lista(cfg.get('turnos')) if isinstance(t, dict) and t.get('nombre') is not None]
    if not turnos:
        turnos = [{'nombre': 'A', 'inicio': 6}, {'nombre': 'B', 'inicio': 14}, {'nombre': 'C', 'inicio': 22}]
    turnos.sort(key=lambda t: int(t.get('inicio', 0)))
    subs = leer('lockers/push') or {}
    if not subs:
        print('Ningún cel tiene el recordatorio activado')
        return
    for i, t in enumerate(turnos):
        ini = int(t.get('inicio', 0))
        sig = int(turnos[(i + 1) % len(turnos)].get('inicio', 0))
        dur = (sig - ini) % 24 or 24
        nombre = str(t['nombre'])
        clave_t = ''.join(c for c in nombre if c not in '.#$[]/')
        for dias in (0, -1):
            base = (ahora + datetime.timedelta(days=dias)).date()
            inicio = datetime.datetime(base.year, base.month, base.day, ini, tzinfo=CR)
            fin = inicio + datetime.timedelta(hours=dur)
            if not (inicio + datetime.timedelta(minutes=minutos) <= ahora < fin):
                continue
            fecha = base.isoformat()
            if leer(f'lockers/hechos/{fecha}/{clave_t}'):
                print(f'Turno {nombre} del {fecha}: ya empezó el recorrido')
                continue
            aviso = f'{fecha}_{clave_t}'
            if leer(f'lockers/avisos/{aviso}'):
                print(f'Turno {nombre} del {fecha}: ya se avisó')
                continue
            datos = json.dumps({
                'title': f'Recordatorio · Turno {nombre}',
                'body': f'Ya pasó {texto_min(minutos)} del turno {nombre} y no se ha empezado el recorrido de lockers.',
                'tag': f'rec-{aviso}'
            })
            enviados = 0
            for sid, s in subs.items():
                try:
                    webpush(
                        subscription_info={'endpoint': s['endpoint'], 'keys': {'p256dh': s['p256dh'], 'auth': s['auth']}},
                        data=datos,
                        vapid_private_key=os.environ['VAPID_PRIVATE'],
                        vapid_claims={'sub': 'https://ryangames500.github.io'},
                        ttl=3600
                    )
                    enviados += 1
                except WebPushException as e:
                    codigo = e.response.status_code if e.response is not None else 0
                    print(f'No llegó a {sid}: {codigo}')
                    if codigo in (404, 410):
                        escribir(f'lockers/push/{sid}', None, 'DELETE')
                except Exception as e:
                    print(f'No llegó a {sid}: {e}')
            escribir(f'lockers/avisos/{aviso}', {'.sv': 'timestamp'})
            print(f'Turno {nombre} del {fecha}: aviso enviado a {enviados} cel(es)')


if __name__ == '__main__':
    main()
