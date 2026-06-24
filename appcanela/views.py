from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required, user_passes_test
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.utils import timezone
from django.db.models import Sum, Count
from .models import Pedido, ItemPedido, Producto, PerfilCliente

def index(request):
    return render(request, 'appcanela/index.html')

def menu(request):
    productos = Producto.objects.filter(disponible=True)
    return render(request, 'appcanela/menu.html', {'productos': productos})

def nosotros(request):
    return render(request, 'appcanela/nosotros.html')

def carrito(request):
    return render(request, 'appcanela/carrito.html')

def login_view(request):
    if request.method == "POST":
        correo = request.POST.get("correo")
        password = request.POST.get("password")
        try:
            user_obj = User.objects.get(email=correo)
        except User.DoesNotExist:
            messages.error(request, "Usuario no encontrado")
            return redirect("login")
        user = authenticate(request, username=user_obj.username, password=password)
        if user:
            login(request, user)
            return redirect(request.GET.get("next", "index"))
        else:
            messages.error(request, "Contraseña incorrecta")
    return render(request, 'appcanela/login.html')

@require_POST
def logout_view(request):
    logout(request)
    return redirect("index")

def registro(request):
    if request.method == "POST":
        nombre = request.POST.get("nombre")
        correo = request.POST.get("correo")
        telefono = (request.POST.get("telefono") or "").strip()
        fecha = request.POST.get("fecha_nacimiento")
        password = request.POST.get("password")
        username = correo

        # Validar teléfono: opcional, pero si viene debe ser +569 + 8 dígitos
        if telefono:
            solo_digitos = telefono.replace("+", "")
            if not (solo_digitos.startswith("569") and solo_digitos[3:].isdigit() and len(solo_digitos) == 11):
                messages.error(request, "El teléfono debe tener 8 dígitos (formato +569 XXXXXXXX).")
                return redirect("registro")

        # Validar contraseña mínima
        if not password or len(password) < 8:
            messages.error(request, "La contraseña debe tener al menos 8 caracteres.")
            return redirect("registro")

        if User.objects.filter(username=username).exists():
            messages.info(request, "El usuario ya existe")
            return redirect("registro")
        user = User.objects.create_user(
            username=username,
            email=correo,
            password=password,
            first_name=nombre
        )
        PerfilCliente.objects.create(
            user=user,
            telefono=telefono,
            fecha_nacimiento=fecha if fecha else None
        )
        login(request, user)
        return redirect("index")
    return render(request, 'appcanela/registro.html')

@require_POST
def procesar_pedido(request):
    metodo_pago = request.POST.get("metodo_pago")

    # El método de pago debe ser uno de los válidos definidos en el modelo
    metodos_validos = [clave for clave, _ in Pedido.PAGO_CHOICES]
    if metodo_pago not in metodos_validos:
        messages.error(request, "Método de pago inválido.")
        return redirect("carrito")

    try:
        subtotal = int(request.POST.get("subtotal", 0))
        total = int(request.POST.get("total", 0))
        num_items = int(request.POST.get("num_items", 0))
    except (ValueError, TypeError):
        messages.error(request, "Datos inválidos en el pedido.")
        return redirect("carrito")

    # Los montos no pueden ser negativos y debe haber al menos un producto
    if subtotal < 0 or total < 0 or num_items < 1:
        messages.error(request, "El pedido no tiene productos válidos.")
        return redirect("carrito")

    direccion = request.POST.get("direccion", "").strip()
    fecha_entrega = request.POST.get("fecha_entrega") or None
    correo_invitado = request.POST.get("correo_invitado", "").strip()
    nombre_invitado = request.POST.get("nombre_invitado", "").strip()

    pedido = Pedido.objects.create(
        usuario=request.user if request.user.is_authenticated else None,
        nombre_cliente=request.user.first_name if request.user.is_authenticated else nombre_invitado,
        metodo_pago=metodo_pago,
        subtotal=subtotal,
        total=total,
        direccion_entrega=direccion,
        fecha_entrega=fecha_entrega,
        correo_invitado=correo_invitado if not request.user.is_authenticated else None,
    )
    for i in range(num_items):
        nombre = request.POST.get(f"item_nombre_{i}")
        precio = request.POST.get(f"item_precio_{i}")
        cantidad = request.POST.get(f"item_qty_{i}")
        # Solo creamos el item si los valores numéricos son realmente números
        if nombre and precio and cantidad:
            try:
                precio_int = int(precio)
                cantidad_int = int(cantidad)
            except (ValueError, TypeError):
                continue  # ignoramos un item corrupto en vez de romper todo el pedido
            if precio_int < 0 or cantidad_int < 1:
                continue
            ItemPedido.objects.create(
                pedido=pedido,
                nombre=nombre,
                precio=precio_int,
                cantidad=cantidad_int,
            )
    request.session['ultimo_pedido_id'] = pedido.id
    return redirect("simulacion_pago")


def confirmacion(request):
    return render(request, 'appcanela/confirmacion.html')


def resumen_pago(request):
    # Página donde se eligen método de pago y datos de entrega antes de pagar.
    # El carrito vive en localStorage; el template lo lee con JS.
    return render(request, 'appcanela/resumen_pago.html')

@login_required
def perfil(request):
    pedidos = Pedido.objects.filter(usuario=request.user).order_by('-creado_en').prefetch_related('items')
    return render(request, 'appcanela/perfil.html', {'pedidos': pedidos})


@login_required
def mis_pedidos(request):
    pedidos = Pedido.objects.filter(usuario=request.user).order_by('-creado_en').prefetch_related('items')
    return render(request, 'appcanela/mis_pedidos.html', {'pedidos': pedidos})

@user_passes_test(lambda u: u.is_staff)
def panel_admin(request):
    hoy = timezone.now().date()
    pedidos_hoy = Pedido.objects.filter(creado_en__date=hoy)
    ventas_hoy = pedidos_hoy.aggregate(Sum("total"))["total__sum"] or 0

    # Clientes registrados: usuarios normales (no staff/admin).
    # Se anota la cantidad de pedidos de cada uno para mostrar su historial resumido.
    clientes = (
        User.objects
        .filter(is_staff=False, is_superuser=False)
        .annotate(num_pedidos=Count("pedido"))
        .order_by("-date_joined")
    )

    context = {
        "pedidos_hoy_count": pedidos_hoy.count(),
        "ventas_hoy": ventas_hoy,
        "total_clientes": clientes.count(),
        "productos": Producto.objects.all(),
        "ultimos_pedidos": Pedido.objects.order_by("-creado_en")[:5],
        "todos_pedidos": Pedido.objects.all().order_by("-creado_en").prefetch_related("items"),
        "clientes": clientes,
    }
    return render(request, 'appcanela/panel_admin.html', context)

@user_passes_test(lambda u: u.is_staff)
@require_POST
def cambiar_estado_pedido(request, pedido_id):
    pedido = get_object_or_404(Pedido, id=pedido_id)
    nuevo_estado = request.POST.get("estado")
    if nuevo_estado in ["pendiente", "preparando", "entregado"]:
        pedido.estado = nuevo_estado
        pedido.save()
    return redirect("panel_admin")


CATEGORIAS_PRODUCTO = [
    ("clasicos", "Clásicos"),
    ("chocolate", "Chocolate"),
    ("premium", "Premium"),
    ("especiales", "Especiales"),
]

# Categorías válidas (solo las claves) para validar lo que llega del formulario
CATEGORIAS_VALIDAS = [clave for clave, _ in CATEGORIAS_PRODUCTO]


def validar_datos_producto(request):
    """
    Valida los datos del formulario de producto.
    Devuelve (datos, error):
      - Si todo está bien: (dict con los datos limpios, None)
      - Si hay un error: (None, "mensaje de error")
    Centraliza la validación para usarla en crear y editar.
    """
    nombre = (request.POST.get("nombre") or "").strip()
    categoria = (request.POST.get("categoria") or "").strip()
    precio_raw = (request.POST.get("precio") or "").strip()
    descripcion = (request.POST.get("descripcion") or "").strip()

    # 1) El nombre no puede quedar vacío
    if not nombre:
        return None, "El nombre del producto es obligatorio."

    # 2) La categoría debe ser una de las permitidas
    if categoria not in CATEGORIAS_VALIDAS:
        return None, "La categoría seleccionada no es válida."

    # 3) El precio debe ser un número entero (no letras ni símbolos)
    if not precio_raw.isdigit():
        return None, "El precio debe contener solo números, sin letras ni símbolos."

    precio = int(precio_raw)

    # 4) El precio debe estar dentro del rango permitido (1 a 50.000)
    if precio < Producto.PRECIO_MIN:
        return None, f"El precio debe ser mayor o igual a ${Producto.PRECIO_MIN}."
    if precio > Producto.PRECIO_MAX:
        return None, f"El precio no puede superar los ${Producto.PRECIO_MAX:,}".replace(",", ".") + "."

    datos = {
        "nombre": nombre,
        "categoria": categoria,
        "precio": precio,
        "descripcion": descripcion,
        "disponible": request.POST.get("estado") == "activo",
    }
    return datos, None


@user_passes_test(lambda u: u.is_staff)
def producto_nuevo(request):
    if request.method == "POST":
        datos, error = validar_datos_producto(request)
        if error:
            # Si algo no validó, avisamos y volvemos a mostrar el formulario
            messages.error(request, error)
            return render(request, "appcanela/producto_form.html", {
                "accion": "Nuevo producto",
                "categorias": CATEGORIAS_PRODUCTO,
            })
        Producto.objects.create(
            nombre=datos["nombre"],
            categoria=datos["categoria"],
            precio=datos["precio"],
            descripcion=datos["descripcion"],
            disponible=datos["disponible"],
            imagen=request.FILES.get("imagen"),
        )
        messages.success(request, "Producto creado correctamente.")
        return redirect("panel_admin")
    return render(request, "appcanela/producto_form.html", {
        "accion": "Nuevo producto",
        "categorias": CATEGORIAS_PRODUCTO,
    })


@user_passes_test(lambda u: u.is_staff)
def producto_editar(request, producto_id):
    producto = get_object_or_404(Producto, id=producto_id)
    if request.method == "POST":
        datos, error = validar_datos_producto(request)
        if error:
            messages.error(request, error)
            return render(request, "appcanela/producto_form.html", {
                "accion": "Editar producto",
                "producto": producto,
                "categorias": CATEGORIAS_PRODUCTO,
            })
        producto.nombre = datos["nombre"]
        producto.categoria = datos["categoria"]
        producto.precio = datos["precio"]
        producto.descripcion = datos["descripcion"]
        producto.disponible = datos["disponible"]
        if request.FILES.get("imagen"):
            producto.imagen = request.FILES.get("imagen")
        producto.save()
        messages.success(request, "Producto actualizado correctamente.")
        return redirect("panel_admin")
    return render(request, "appcanela/producto_form.html", {
        "accion": "Editar producto",
        "producto": producto,
        "categorias": CATEGORIAS_PRODUCTO,
    })


@user_passes_test(lambda u: u.is_staff)
@require_POST
def producto_eliminar(request, producto_id):
    producto = get_object_or_404(Producto, id=producto_id)
    producto.delete()
    return redirect("panel_admin")

def simulacion_pago(request):
    pedido_id = request.session.get('ultimo_pedido_id')
    pedido = get_object_or_404(Pedido, id=pedido_id) if pedido_id else None
    perfil = None
    if request.user.is_authenticated:
        perfil, _ = PerfilCliente.objects.get_or_create(user=request.user)

    if request.method == 'POST':
        resultado = request.POST.get('resultado', 'aprobado')

        # Guardar tarjeta si es usuario registrado y pagó con tarjeta
        if request.user.is_authenticated and perfil and resultado == 'aprobado':
            guardar = request.POST.get('guardar_tarjeta')
            num = request.POST.get('num_tarjeta', '').replace(' ', '')
            if guardar and len(num) >= 4:
                perfil.tarjeta_ultimos4 = num[-4:]
                perfil.tarjeta_nombre = request.POST.get('nombre_tarjeta', '')
                perfil.tarjeta_vencimiento = request.POST.get('vencimiento', '')
                perfil.save()

        return render(request, 'appcanela/pago_resultado.html', {
            'pedido': pedido,
            'resultado': resultado,
        })

    return render(request, 'appcanela/simulacion_pago.html', {
        'pedido': pedido,
        'perfil': perfil,
    })