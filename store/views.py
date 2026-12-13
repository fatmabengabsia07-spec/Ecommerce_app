from django.shortcuts import render, redirect
from django.http import JsonResponse
import json
import datetime
from .models import * 
from .utils import cookieCart, cartData, guestOrder
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.forms import UserCreationForm
from django.contrib import messages
from .forms import SignUpForm
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_GET
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator


from django.shortcuts import render
from .models import Product
from .utils import cartData  # ta fonction utilitaire panier

def store(request):
    # Récupérer les données du panier
    data = cartData(request)
    cartItems = data['cartItems']

    # Récupérer les lettres disponibles pour filtrer
    letters = Product.objects.values_list('name', flat=True)
    letters = sorted(set(name[0].upper() for name in letters if name))

    # Récupérer les paramètres GET
    q = request.GET.get('q', '').strip()
    letter = request.GET.get('letter', '').upper()
    min_price = request.GET.get('min_price')
    max_price = request.GET.get('max_price')

    # Base queryset
    products = Product.objects.all()

    # Filtrage par lettre
    if letter:
        products = products.filter(name__istartswith=letter)
    elif q:  # Filtrage par recherche textuelle
        products = products.filter(name__icontains=q)

    # Filtrage prix
    if min_price:
        products = products.filter(price__gte=min_price)
    if max_price:
        products = products.filter(price__lte=max_price)

    context = {
        'products': products,
        'letters': letters,
        'selected_letter': letter,
        'query': q,
        'min_price': min_price or '',
        'max_price': max_price or '',
        'cartItems': cartItems,
        'is_admin': request.user.is_authenticated and request.user.username == 'admin',
    }

    return render(request, 'store/store.html', context)



def cart(request):
    data = cartData(request)
    cartItems = data['cartItems']
    order = data['order']
    items = data['items']

    context = {'items': items, 'order': order, 'cartItems': cartItems}
    return render(request, 'store/cart.html', context)

def checkout(request):
    if request.user.is_authenticated:
        customer = request.user.customer
        order, created = Order.objects.get_or_create(customer=customer, complete=False)
        items = order.orderitem_set.all()
    else:
        items = []
        order = {'get_cart_total': 0, 'get_cart_items': 0}

    # Vérifier si au moins un produit contient "personnalisé"
    personalized_exists = any("personnalisé" in item.product.name.lower() for item in items)

    context = {
        'items': items,
        'order': order,
        'personalized_exists': personalized_exists,
    }
    return render(request, 'store/checkout.html', context)

def updateItem(request):
    data = json.loads(request.body)
    productId = data['productId']
    action = data['action']

    if request.user.is_authenticated:
        try:
            customer = request.user.customer
        except Customer.DoesNotExist:
            customer = Customer.objects.create(
                user=request.user,
                name=request.user.username,
                email=''  # Adjust if you collect email
            )
        product = Product.objects.get(id=productId)
        order, created = Order.objects.get_or_create(customer=customer, complete=False)
        orderItem, created = OrderItem.objects.get_or_create(order=order, product=product)

        if action == 'add':
            orderItem.quantity += 1
        elif action == 'remove':
            orderItem.quantity -= 1

        orderItem.save()

        if orderItem.quantity <= 0:
            orderItem.delete()

        return JsonResponse('Item was added', safe=False)
    else:
        return JsonResponse('User not authenticated', status=401, safe=False)
from django.http import HttpResponse
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
from io import BytesIO
from django.conf import settings
from datetime import datetime
import os
@csrf_exempt


@csrf_exempt
def processOrder(request):
    if request.method == 'POST':
        # ----- Gestion client -----
        phone = request.POST.get('phone', '').strip()

        if request.user.is_authenticated:
            try:
                customer = request.user.customer
            except Customer.DoesNotExist:
                customer = Customer.objects.create(
                    user=request.user,
                    name=request.user.username,
                    email=request.user.email or '',
                )
            # Sauvegarder le numéro si fourni
            if phone:
                customer.phone = phone
                customer.save()

            order, created = Order.objects.get_or_create(customer=customer, complete=False)
            # Save phone to the Order model
            if phone:
                order.phone = phone
                order.save()
        else:
            customer = Customer.objects.create(
                name=request.POST.get('name', 'Invité'),
                email=request.POST.get('email', ''),
                phone=phone
            )
            order = Order.objects.create(customer=customer, complete=False, phone=phone)

        # ----- Sauvegarde notes + images par produit -----
        for item in order.orderitem_set.all():
            # Note
            note_key = f"note_{item.id}"
            note_value = request.POST.get(note_key)
            if note_value:
                item.note = note_value
                item.save()

            # Images
            img_key = f"images_{item.id}"
            for f in request.FILES.getlist(img_key):
                OrderItemImage.objects.create(order_item=item, image=f)

        # ----- Marquer la commande comme complète -----
        order.complete = True
        order.save()

        # ----- Génération PDF -----
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4)
        elements = []

        styles = getSampleStyleSheet()
        styles.add(ParagraphStyle(name="TitleCenter", fontSize=18, alignment=1, spaceAfter=20))

        elements.append(Paragraph(f"Receipt - Order #{order.id}", styles["TitleCenter"]))
        elements.append(Paragraph(f"Customer: {customer.name}", styles["Normal"]))
        elements.append(Paragraph(f"Email: {customer.email}", styles["Normal"]))
        elements.append(Paragraph(f"Phone: {order.phone or 'N/A'}", styles["Normal"]))
        elements.append(Spacer(1, 12))

        # Tableau des produits
        data = [["Product", "Quantity", "Price", "Total", "Note"]]
        for item in order.orderitem_set.all():
            data.append([
                item.product.name,
                str(item.quantity),
                f"{item.product.price:.2f}",
                f"{item.get_total:.2f}",
                item.note or ""
            ])
        data.append(["", "", "", "Total", f"{order.get_cart_total:.2f} TND"])

        table = Table(data, colWidths=[5*cm, 2*cm, 3*cm, 3*cm, 5*cm])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.yellow),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ]))
        elements.append(table)

        # Images par produit
        for item in order.orderitem_set.all():
            if item.images.exists():
                elements.append(Spacer(1, 12))
                elements.append(Paragraph(f"Images for {item.product.name}:", styles["Normal"]))
                row_imgs = []
                for img in item.images.all():
                    try:
                        img_path = img.image.path
                        if os.path.exists(img_path):
                            img_el = Image(img_path, width=4*cm, height=4*cm)
                            row_imgs.append(img_el)
                    except:
                        pass
                if row_imgs:
                    elements.append(Table([row_imgs]))

        doc.build(elements)
        pdf = buffer.getvalue()
        buffer.close()

        response = HttpResponse(content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="receipt_order_{order.id}.pdf"'
        response.write(pdf)
        return response



from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login
from django.contrib import messages

def login_view(request):
    if request.user.is_authenticated:
        return redirect('store')

    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            # Check if the user is admin
            if username == 'admin':
                return redirect('store')  # Redirect to product addition page
            return redirect('store')  # Redirect to store for non-admin users
        else:
            messages.error(request, 'Invalid credentials')
    
    return render(request, 'accounts/login.html')

def signup_view(request):
    if request.user.is_authenticated:
        return redirect('store')

    form = SignUpForm()
    if request.method == 'POST':
        form = SignUpForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data.get('username')

            # 🔒 Vérification du username
            if username.lower() == "admin":
                messages.error(request, "You cannot use 'admin' as a username.")
                return render(request, 'accounts/signup.html', {'form': form})

            # Création utilisateur
            user = form.save()
            Customer.objects.create(
                user=user,
                name=user.username,
                email=user.email if user.email else ''
            )
            messages.success(request, 'Account created successfully! Please log in.')
            return redirect('login')
        else:
            messages.error(request, 'Error creating account. Please check the form.')
    
    return render(request, 'accounts/signup.html', {'form': form})

def logout_view(request):
    logout(request)
    return redirect('store')

from django.http import JsonResponse
import json
from django.contrib.auth.decorators import login_required
from .models import Product, Like
@login_required
def toggle_like(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            product_id = data.get('product_id')
            if not product_id:
                return JsonResponse({'error': 'Missing product_id'}, status=400)
            product = Product.objects.get(id=product_id)
            like, created = Like.objects.get_or_create(user=request.user, product=product)
            if not created:
                like.delete()
                return JsonResponse({'liked': False})
            return JsonResponse({'liked': True})
        except Product.DoesNotExist:
            return JsonResponse({'error': 'Product not found'}, status=404)
        except Exception as e:
            print("Erreur:", e)
            return JsonResponse({'error': str(e)}, status=500)
    return JsonResponse({'error': 'Invalid request method'}, status=405)

@login_required
def liked_products(request):
    liked = Like.objects.filter(user=request.user).select_related('product')
    products = [like.product for like in liked]
    data = cartData(request)  # From your utils
    cartItems = data['cartItems']
    return render(request, 'store/liked_products.html', {'products': products, 'cartItems': cartItems})
@login_required
@require_GET
def is_liked(request, product_id):
    liked = Like.objects.filter(user=request.user, product_id=product_id).exists()
    return JsonResponse({'liked': liked})

from django.contrib.auth.decorators import login_required
from .forms import ProductForm  # You'll create this form
from .models import Product

@login_required
def add_product(request):
    # Check if the user is admin
    if request.user.username != 'admin':
        messages.error(request, 'Access denied. Admin only.')
        return redirect('store')

    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES)  # Handle file uploads for image
        if form.is_valid():
            form.save()
            messages.success(request, 'Product added successfully!')
            return redirect('store')
        else:
            messages.error(request, 'Error adding product. Please check the form.')
    else:
        form = ProductForm()

    return render(request, 'store/add_product.html', {'form': form})

from django.shortcuts import redirect, get_object_or_404
from django.contrib.auth.decorators import user_passes_test
from .models import Product

@login_required
@user_passes_test(lambda u: u.username == 'admin')
def delete_product(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        product.delete()
        return redirect('store')
    else:
        # Optionnel : afficher une page de confirmation (ou juste rediriger)
        return redirect('store')
    
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import JsonResponse
from decimal import Decimal, InvalidOperation
from .models import Product

@login_required
@user_passes_test(lambda u: u.username == 'admin')
@csrf_exempt
def edit_product(request, pk):
    if request.method == 'POST':
        try:
            product = Product.objects.get(pk=pk)
            # Pour gérer fichier, on utilise request.FILES
            name = request.POST.get('name')
            price = request.POST.get('price')
            digital = request.POST.get('digital') == 'on'  # Checkbox
            image = request.FILES.get('image')

            if not name or not price:
                return JsonResponse({'error': 'Name and price are required'}, status=400)

            product.name = name
            try:
                product.price = Decimal(price)
            except (InvalidOperation, TypeError):
                return JsonResponse({'error': 'Invalid price'}, status=400)

            product.digital = digital
            if image:
                product.image = image

            product.save()
            return JsonResponse({'message': 'Product modified successfully'})

        except Product.DoesNotExist:
            return JsonResponse({'error': 'Product not found'}, status=404)
        except Exception as e:
            import traceback
            traceback.print_exc()
            return JsonResponse({'error': 'Erreur server'}, status=500)
    else:
        return JsonResponse({'error': 'HTTP method not allowed'}, status=405)
@login_required
@user_passes_test(lambda u: u.username == 'admin')
def orders(request):
    # Fetch all completed orders
    orders = Order.objects.filter(complete=True).select_related('customer').order_by('-date_ordered')
    cartItems = cartData(request)['cartItems']
    
    context = {
        'orders': orders,
        'cartItems': cartItems,
    }
    return render(request, 'store/orders.html', context)
@login_required
@user_passes_test(lambda u: u.username == 'admin')
def delete_order(request, pk):
    order = get_object_or_404(Order, pk=pk)
    if request.method == 'POST':
        order.delete()
        messages.success(request, f'order #{pk} marked as delivered and deleted.')
        return redirect('orders')
    else:
        messages.error(request, 'Unauthorized method.')
        return redirect('orders')
from django.shortcuts import render
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import Sum, Count
from .models import Order, OrderItem, Product, Like, Customer
from .utils import cartData

@login_required
@user_passes_test(lambda u: u.username == 'admin')
def stats(request):
    try:
        # Get cart items for the navbar
        cartItems = cartData(request)['cartItems']

        # Best Customer (top 1 and top 5)
        top_customers = Order.objects.filter(complete=True)\
            .values('customer__name')\
            .annotate(total_spent=Sum('orderitem__product__price') * Sum('orderitem__quantity'))\
            .order_by('-total_spent')[:5]
        best_customer = top_customers.first() if top_customers else {'customer__name': 'No Data', 'total_spent': 0.00}

        # Most Sold Product (top 1 and top 5)
        top_sold_products = OrderItem.objects.filter(order__complete=True)\
            .values('product__name')\
            .annotate(total_quantity=Sum('quantity'))\
            .order_by('-total_quantity')[:5]
        most_sold_product = top_sold_products.first() if top_sold_products else {'product__name': 'No Data', 'total_quantity': 0}

        # Most Liked Product (top 1 and top 5)
        top_liked_products = Like.objects.values('product__name')\
            .annotate(like_count=Count('product'))\
            .order_by('-like_count')[:5]
        most_liked_product = top_liked_products.first() if top_liked_products else {'product__name': 'No Data', 'like_count': 0}

        context = {
            'cartItems': cartItems,
            'best_customer': best_customer,
            'most_sold_product': most_sold_product,
            'most_liked_product': most_liked_product,
            'top_customers': list(top_customers) if top_customers else [],
            'top_sold_products': list(top_sold_products) if top_sold_products else [],
            'top_liked_products': list(top_liked_products) if top_liked_products else [],
        }
        return render(request, 'store/stats.html', context)
    except Exception as e:
        from django.contrib import messages
        messages.error(request, f'Error loading statistics: {str(e)}')
        return render(request, 'store/stats.html', {'cartItems': cartItems})
    
def About_Us(request):
    return render(request, 'store/About_Us.html')
def Contact (request):
    return render(request, 'store/Contact.html')