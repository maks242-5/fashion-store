from decimal import Decimal
from django.contrib import messages
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from catalog.models import Product
from orders.models import Order, OrderItem
from .cart import Cart


def _invalidate_catalog_cache():
    try:
        cache.delete('catalog_products_base')
        cache.delete('catalog_featured_products')
    except Exception:
        pass


@require_POST
def cart_add(request, product_id):
    cart = Cart(request)
    product = get_object_or_404(Product, id=product_id)

    try:
        quantity = int(request.POST.get('quantity', 1))
    except (TypeError, ValueError):
        quantity = 1

    if quantity < 1:
        messages.warning(request, 'Кількість товару має бути не менше 1.')
        return redirect('cart:cart_detail')

    if product.stock_quantity <= 0:
        messages.error(request, f'Товару "{product.title}" немає в наявності.')
        return redirect('cart:cart_detail')

    if quantity > product.stock_quantity:
        messages.warning(
            request,
            f'Доступно лише {product.stock_quantity} шт. товару "{product.title}".',
        )
        quantity = product.stock_quantity

    cart.add(product=product, quantity=quantity)
    return redirect('cart:cart_detail')


def cart_remove(request, product_id):
    cart = Cart(request)
    product = get_object_or_404(Product, id=product_id)
    cart.remove(product)
    return redirect('cart:cart_detail')


@transaction.atomic
def cart_detail(request):
    cart = Cart(request)

    if request.method == 'POST':
        if len(cart) == 0:
            return redirect('cart:cart_detail')

        first_name = (request.POST.get('first_name') or '').strip()
        last_name = (request.POST.get('last_name') or '').strip()
        email = (request.POST.get('email') or '').strip()
        phone = (request.POST.get('phone') or '').strip()
        city = (request.POST.get('city') or '').strip()
        address = (request.POST.get('address') or '').strip()

        if not all([first_name, last_name, email, phone, city, address]):
            messages.error(request, 'Заповніть усі поля для доставки.')
            return render(request, 'cart/detail.html', {'cart': cart})

        order = Order.objects.create(
            user=request.user if request.user.is_authenticated else None,
            first_name=first_name,
            last_name=last_name,
            email=email,
            phone=phone,
            city=city,
            address=address,
            paid=True,
        )

        subtotal = Decimal('0.00')

        for item in cart:
            product = Product.objects.select_for_update().get(pk=item['product'].pk)
            qty = int(item['quantity'])

            if qty < 1 or product.stock_quantity < qty:
                transaction.set_rollback(True)
                messages.error(
                    request,
                    f'Недостатньо товару "{product.title}" на складі (доступно: {product.stock_quantity} шт.).',
                )
                return render(request, 'cart/detail.html', {'cart': cart})

            server_price = Decimal(str(product.price))
            subtotal += server_price * qty

            OrderItem.objects.create(
                order=order,
                product=product,
                price=server_price,
                quantity=qty,
            )

            product.stock_quantity -= qty
            product.save(update_fields=['stock_quantity'])

        _invalidate_catalog_cache()
        cart.clear()

        send_mail(
            subject=f'TechZone: Замовлення #{order.id} успішно оплачено!',
            message=f'Дякуємо, {order.first_name}! Ваше замовлення #{order.id} на суму {subtotal} ₴ оплачено та прийнято в обробку.',
            from_email='noreply@techzone.ua',
            recipient_list=[order.email],
            fail_silently=True,
        )

        return render(request, 'orders/created.html', {'order': order})

    return render(request, 'cart/detail.html', {'cart': cart})