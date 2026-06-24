# Cómo correr

1. pip install -r requirements.txt
2. python manage.py migrate
3. python manage.py runserver
4. http://127.0.0.1:8000

## Usuarios de prueba
- Admin:   admin@cinnarolls.cl   / admin12345
- Cliente: maria@correo.cl       / cliente12345

## Cambios de esta versión
- Ojo para ver/ocultar contraseña (login y registro)
- Teléfono: prefijo fijo +56 9 + solo 8 dígitos numéricos (validado en navegador y servidor)
- En el pago: efectivo NO pide tarjeta (muestra aviso); crédito/débito piden tarjeta
  con título "Ingresa los datos de tu tarjeta"
- Se quitó "¿Cómo te llamamos?" del paso de pago
- Carrito: solo botón "Finalizar pedido"
  - Usuario logueado -> va directo al resumen de pago
  - Invitado -> va al login; "Continuar como invitado" lleva al resumen de pago (página aparte)
