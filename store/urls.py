from django.urls import path

from . import views

urlpatterns = [
	#Leave as empty string for base url
	path('', views.store, name="store"),
	path('cart/', views.cart, name="cart"),
	path('checkout/', views.checkout, name="checkout"),
	path('update_item/', views.updateItem, name="update_item"),
    path('process_order/', views.processOrder, name="process_order"),
	path('login/', views.login_view, name='login'),
    path('signup/', views.signup_view, name='signup'),
    path('logout/', views.logout_view, name='logout'),
	path('toggle_like/', views.toggle_like, name='toggle_like'),	path('liked-products/', views.liked_products, name='liked-products'),
	path('is_liked/<int:product_id>/', views.is_liked, name='is_liked'),
	path('add-product/', views.add_product, name='add_product'),  # New URL for adding products
    path('delete_product/<int:pk>/', views.delete_product, name='delete_product'),
	path('edit_product/<int:pk>/', views.edit_product, name='edit_product'),
    path('orders/', views.orders, name='orders'),  # New URL for orders
    path('delete_order/<int:pk>/', views.delete_order, name='delete_order'),  # New URL for delete order
    path('stats/', views.stats, name='stats'),
    path('about/', views.About_Us, name='About_Us'),
	path('Contact/', views.Contact, name='Contact'),

]
