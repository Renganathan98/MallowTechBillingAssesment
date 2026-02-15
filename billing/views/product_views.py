from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from billing.forms import ProductForm
from billing.models import Product

class ProductListView(View):
    def get(self, request):
        products = Product.objects.all()
        return render(request, 'billing/product_list.html', {'products': products})


class ProductCreateView(View):
    def get(self, request):
        form = ProductForm()
        return render(request, 'billing/product_form.html', {
            'form': form,
            'title': 'Add Product',
        })

    def post(self, request):
        form = ProductForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Product created successfully.')
            return redirect('billing:product_list')
        return render(request, 'billing/product_form.html', {
            'form': form,
            'title': 'Add Product',
        })


class ProductUpdateView(View):
    def get(self, request, pk):
        product = get_object_or_404(Product, pk=pk)
        form = ProductForm(instance=product)
        return render(request, 'billing/product_form.html', {
            'form': form,
            'title': f'Edit: {product.name}',
            'product': product,
        })

    def post(self, request, pk):
        product = get_object_or_404(Product, pk=pk)
        form = ProductForm(request.POST, instance=product)
        if form.is_valid():
            form.save()
            messages.success(request, 'Product updated successfully.')
            return redirect('billing:product_list')
        return render(request, 'billing/product_form.html', {
            'form': form,
            'title': f'Edit: {product.name}',
            'product': product,
        })


class ProductDeleteView(View):
    def get(self, request, pk):
        product = get_object_or_404(Product, pk=pk)
        return render(request, 'billing/product_confirm_delete.html', {
            'product': product,
        })

    def post(self, request, pk):
        product = get_object_or_404(Product, pk=pk)
        product.delete()
        messages.success(request, 'Product deleted successfully.')
        return redirect('billing:product_list')
