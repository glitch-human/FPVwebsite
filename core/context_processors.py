from .models import Component, Article, WishlistItem

KNOWLEDGE_GROUPS = [
    {
        'label': 'Civilian Division',
        'items': [
            ('international_law', 'International Law'),
            ('civilian_piloting', 'Civilian Piloting'),
        ],
    },
    {
        'label': 'Tactical Division',
        'items': [
            ('tactics', 'Military Tactics'),
            ('ew_interference', 'EW & Interference'),
        ],
    },
]

def categories(request):
    cart = request.session.get('cart', {})

    wishlist_count = 0
    if request.user.is_authenticated:
        wishlist_count = WishlistItem.objects.filter(user=request.user).count()

    return {
        'component_categories': Component.CATEGORY_CHOICES,
        'article_categories': Article.CATEGORY_CHOICES,
        'knowledge_groups': KNOWLEDGE_GROUPS,
        'cart_count': sum(cart.values()) if cart else 0,
    }