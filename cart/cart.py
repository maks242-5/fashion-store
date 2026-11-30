from decimal import Decimal
from catalog.models import Product


class Cart:
    def __init__(self, request):
        self.session = request.session
        cart = self.session.get('cart')
        if not cart:
            cart = self.session['cart'] = {}
        self.cart = cart

    def add(self, product, quantity=1, override_quantity=False):
        quantity = int(quantity)
        if quantity < 1:
            return

        if hasattr(product, 'stock_quantity') and product.stock_quantity is not None:
            if product.stock_quantity <= 0:
                return
            quantity = min(quantity, product.stock_quantity)

        product_id = str(product.id)
        if product_id not in self.cart:
            self.cart[product_id] = {'quantity': 0, 'price': str(product.price)}

        if override_quantity:
            new_qty = quantity
        else:
            new_qty = self.cart[product_id]['quantity'] + quantity

        if hasattr(product, 'stock_quantity') and product.stock_quantity is not None:
            new_qty = min(new_qty, product.stock_quantity)

        if new_qty < 1:
            self.cart.pop(product_id, None)
        else:
            self.cart[product_id]['quantity'] = new_qty
            self.cart[product_id]['price'] = str(product.price)

        self.save()

    def remove(self, product):
        product_id = str(product.id)
        if product_id in self.cart:
            del self.cart[product_id]
            self.save()

    def save(self):
        self.session.modified = True

    def clear(self):
        if 'cart' in self.session:
            del self.session['cart']
            self.save()

    def __iter__(self):
        product_ids = list(self.cart.keys())
        products = {
            str(p.id): p
            for p in Product.objects.filter(id__in=product_ids).prefetch_related('images')
        }

        for product_id, raw_item in list(self.cart.items()):
            product = products.get(product_id)
            if not product:
                continue
            server_price = Decimal(str(product.price))
            qty = int(raw_item.get('quantity', 1))
            yield {
                'product': product,
                'price': server_price,
                'quantity': qty,
                'total_price': server_price * qty,
            }

    def __len__(self):
        return sum(int(item.get('quantity', 0)) for item in self.cart.values())

    def get_total_price(self):
        return sum(item['total_price'] for item in self)