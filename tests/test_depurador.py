from agente_diagnostico.seguridad import Depurador, reducir
from agente_diagnostico.seguridad.depurador import (
    MARCA_BLOQUE,
    MARCA_CORREO,
    MARCA_CURP,
    MARCA_HOST,
    MARCA_IP,
    MARCA_LLAVE,
    MARCA_RFC,
    MARCA_SECRETO,
    MARCA_TOKEN,
)

ENCABEZADOS = ["authorization", "cookie", "x-token"]


def test_quita_tokens_y_secretos():
    texto = (
        "Authorization: Bearer abcdefghijklmnop.qrstuv\n"
        'password=SuperSecreta1 token: "abc123xyz" db_password=otraClave api_key=AKIA1234\n'
        "jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.abcDEF123456\n"
        "x-token: valor-del-encabezado; Cookie: sesion=zzz"
    )
    r = Depurador(encabezados_sensibles=ENCABEZADOS).depurar(texto)
    for secreto in (
        "abcdefghijklmnop",
        "SuperSecreta1",
        "abc123xyz",
        "otraClave",
        "AKIA1234",
        "eyJhbGci",
        "valor-del",
        "zzz",
    ):
        assert secreto not in r.texto
    assert MARCA_TOKEN in r.texto and MARCA_SECRETO in r.texto
    assert r.conteos["clave_valor"] >= 4 and r.total >= 6


def test_quita_datos_personales():
    texto = "RFC XAXX010101000 y xaxx010101000, CURP XEXX010101HNEXXXA4, correo persona@ejemplo.test"
    r = Depurador().depurar(texto)
    assert r.texto.count(MARCA_RFC) == 2
    assert MARCA_CURP in r.texto and MARCA_CORREO in r.texto
    assert "XAXX" not in r.texto and "persona@" not in r.texto


def test_rfc_exige_fecha_valida():
    # 13 caracteres con forma de RFC pero mes 13: no es un RFC.
    assert Depurador().depurar("codigo ABCD991301XYZ").texto == "codigo ABCD991301XYZ"


def test_ips_y_hosts_internos():
    d = Depurador(dominios_internos=["ejemplo.test"])
    r = d.depurar(
        '10.244.148.186:43774 - "GET https://servicios.ejemplo.test/svc-docs/x" y version 999.1.1.1'
    )
    assert MARCA_IP in r.texto and "10.244" not in r.texto
    assert MARCA_HOST in r.texto and "ejemplo.test" not in r.texto
    assert "999.1.1.1" in r.texto  # no es una IP válida
    assert Depurador(enmascarar_ips=False).depurar("10.0.0.1").texto == "10.0.0.1"


def test_llaves_cadenas_de_conexion_y_bloques():
    llave = "-----BEGIN RSA PRIVATE KEY-----\nMIIEvQIBADANBg\n-----END RSA PRIVATE KEY-----"
    bloque = "aB3" * 40
    r = Depurador().depurar(f"{llave}\noracle://usuario:clave123@bd:1521/XE\ndato={bloque}")
    assert MARCA_LLAVE in r.texto and "MIIEvQ" not in r.texto
    assert f"oracle://usuario:{MARCA_SECRETO}@bd" in r.texto
    assert MARCA_BLOQUE in r.texto and bloque not in r.texto


def test_no_destruye_lo_que_sirve_para_diagnosticar():
    texto = (
        "2026-10-23T11:39:42.988-06:00 GET /svc-docs/documentos?id_documento=3f0c2a9e-1b7d-4c55-9e21-5a6b7c8d9e0f 404\n"
        "/repositorio/documentos/2026/AREA/2026-A-A-NAC-P-C-09-210-00000001/77ba6dce-308d-49dc-8888-1a70eed361ba\n"
        "max_tokens=16000 token_publico = x\n"
        "acceso = Depends(validar_token_publico); token = Depends(validar_token_publico)\n"
        "password=None"
    )
    assert Depurador().depurar(texto).texto == texto


def test_depura_estructuras():
    valor = {"app": "x", "contiene": "Bearer abcdefghijklmnop", "lista": ["password=abc12345"], "n": 5}
    depurado = Depurador().depurar_valor(valor)
    assert depurado["contiene"] == f"Bearer {MARCA_TOKEN}"
    assert depurado["lista"] == [f"password={MARCA_SECRETO}"] and depurado["n"] == 5


def test_reducir_conserva_inicio_y_final():
    lineas = [f"2026-10-23T11:00:{i % 60:02d} linea {i}" for i in range(2000)]
    texto, truncada = reducir("\n".join(lineas), 4000)
    assert truncada and len(texto.encode()) <= 4000
    assert "linea 0" in texto and "linea 1999" in texto and "omitidas" in texto


def test_reducir_colapsa_repetidas_y_no_trunca_lo_corto():
    texto = "\n".join(
        ["2026-10-23T11:00:01 error X", "2026-10-23T11:00:02 error X", "2026-10-23T11:00:03 error X", "fin"]
    )
    reducido, truncada = reducir(texto, 10_000)
    assert not truncada and "repetida 2 veces" in reducido and reducido.endswith("fin")
    enorme, truncada = reducir("x" * 50_000, 1000)
    assert truncada and len(enorme.encode()) <= 1000


def test_cookies_de_sesion_se_ocultan_completas():
    d = Depurador(encabezados_sensibles=["cookie", "set-cookie"])
    cookie = d.depurar("Cookie: lang=es; JSESSIONID=9F2A7C1B33D4E5; csrftoken=abcd1234efgh").texto
    assert cookie == "Cookie: [ENCABEZADO_OMITIDO]"
    respuesta = d.depurar("Set-Cookie: SESSION=abc123; Path=/; HttpOnly").texto
    assert respuesta == "Set-Cookie: [ENCABEZADO_OMITIDO]"
    en_json = d.depurar('{"cookie": "lang=es; JSESSIONID=9F2A", "estatus": 200}').texto
    assert "9F2A" not in en_json and '"estatus": 200' in en_json
    # Sin el nombre del encabezado, las cookies de sesión conocidas también se reconocen.
    sueltas = (
        Depurador()
        .depurar(
            "JSESSIONID=9F2A7C1B33D4E5, PHPSESSID=abc123def456; csrftoken=zz99yy88xx connect.sid=s%3Aabc"
        )
        .texto
    )
    for secreto in ("9F2A7C1B33D4E5", "abc123def456", "zz99yy88xx", "s%3Aabc"):
        assert secreto not in sueltas


def test_secretos_con_parentesis_y_llamadas_en_el_codigo():
    d = Depurador()
    assert d.depurar("password=Abc(123)xyz").texto == f"password={MARCA_SECRETO}"
    assert d.depurar('password="hunter(2)"').texto == f'password="{MARCA_SECRETO}"'
    assert d.depurar("pwd=hunter2)").texto == f"pwd={MARCA_SECRETO}"
    # Una llamada sin comillas es código y se conserva para el diagnóstico.
    assert d.depurar("password = obtener_clave()").texto == "password = obtener_clave()"
    assert d.depurar('token = os.getenv("TOKEN")').texto == 'token = os.getenv("TOKEN")'
