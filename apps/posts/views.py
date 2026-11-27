from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .forms import PostForm
from .models import Post


@login_required(login_url='login')
def create_post(request):
    if request.method == 'POST':
        form = PostForm(request.POST, request.FILES)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = request.user
            post.save()
            return redirect('legacy_home')
    else:
        form = PostForm()

    return render(
        request,
        'home.html',
        {
            'form': form,
            'posts': Post.objects.filter(group__isnull=True)
            .select_related('author')[:10],
            'recommendations': [],
        },
    )
