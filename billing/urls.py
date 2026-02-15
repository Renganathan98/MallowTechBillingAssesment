from django.urls import path

from . import views

app_name = 'billing'

urlpatterns = [
    # Dashboard
    path('', views.DashboardView.as_view(), name='dashboard'),

    # Product CRUD
    path('products/', views.ProductListView.as_view(), name='product_list'),
    path('products/add/', views.ProductCreateView.as_view(), name='product_create'),
    path('products/<int:pk>/edit/', views.ProductUpdateView.as_view(), name='product_update'),
    path('products/<int:pk>/delete/', views.ProductDeleteView.as_view(), name='product_delete'),

    # Billing
    path('billing/', views.BillingPageView.as_view(), name='billing_page'),
    path(
        'billing/<uuid:transaction_id>/summary/',
        views.BillSummaryView.as_view(),
        name='bill_summary',
    ),

    # Purchase History
    path('history/', views.PurchaseHistorySearchView.as_view(), name='purchase_history_search'),
    path(
        'history/<str:email>/',
        views.PurchaseHistoryView.as_view(),
        name='purchase_history',
    ),
]
