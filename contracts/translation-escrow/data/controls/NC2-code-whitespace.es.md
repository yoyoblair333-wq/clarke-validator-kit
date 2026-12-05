---
title: Probar un Intelligent Contract en Direct Mode
description: Ejecuta las pruebas del contrato dentro del proceso de pruebas, simula la web y el modelo, y comprueba lo que verán los validadores.
---

# Probar un Intelligent Contract en Direct Mode

Direct Mode ejecuta tu contrato dentro del proceso de pruebas con el SDK de Python real de GenVM. Las pruebas en Direct Mode se ejecutan sin Docker y sin un nodo en marcha, así que una batería completa suele terminar en segundos.

## Instalación

```bash
python3  -m venv .venv   
.venv/bin/pip install genlayer-test==0.29.2 pytest
```

La primera ejecución descarga una sola vez la versión de GenVM, unos 217 MB, en `~/.cache/gltest-direct/`. Las ejecuciones siguientes la reutilizan y arrancan en menos de 5 segundos.

## Escribir una prueba

Cada prueba recibe el fixture `direct_vm`. Sigue estos pasos en orden:

1. Despliega el contrato con `direct_deploy` y guarda el objeto que devuelve.
2. Registra un mock para cada petición web y cada prompt con `mock_web` y `mock_llm`.
3. Llama al método que quieres probar, como lo haría el líder.
4. Ejecuta `direct_vm.run_validator()` para repetir el validador capturado y comprobar que está de acuerdo.

```python
def test_agrees(direct_vm, direct_deploy):
        c = direct_deploy("contract.py")

    direct_vm.mock_llm(r"sentiment", '{"label": "positive"}')
    c.classify("Works well.")
	assert direct_vm.run_validator()  is True 
```

## Lo que Direct Mode no comprueba

<Callout type="warning">
  Direct Mode no aplica todas las reglas de GenVM. Nunca tomes una prueba que pasa en Direct Mode como prueba de que un contrato es seguro para desplegarlo con fondos reales.
</Callout>

La tabla recoge las tres diferencias que más importan.

| Comportamiento | Direct Mode | Red |
|---|---|---|
| Un método de vista que escribe | la escritura se conserva | la escritura se descarta |
| Una llamada a un método sin `@gl.public` | permitida | rechazada |
| Respuestas del modelo | tu mock | un modelo real en cada validador |

## Próximos pasos

Lee la [guía del principio de equivalencia](https://docs.genlayer.com/developers/intelligent-contracts/equivalence-principle) antes de escribir un validador. Cuando tus pruebas pasen, despliega en studionet y compara una transacción real con tu prueba; cuenta con 2 o 3 minutos para una transacción con 5 validadores.
