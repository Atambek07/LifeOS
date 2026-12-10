from django.urls import path

from apps.life import views

urlpatterns = [
    path("life/", views.LifeView.as_view(), name="life"),
    path("life/exams/", views.ExamListView.as_view(), name="life-exams"),
    path("life/exams/<uuid:pk>/", views.ExamDetailView.as_view(), name="life-exam"),
    path("life/prep/<uuid:pk>/done/", views.PrepDoneView.as_view(), name="life-prep-done"),
    path("life/expenses/", views.ExpenseListView.as_view(), name="life-expenses"),
    path("life/expenses/<uuid:pk>/", views.ExpenseDetailView.as_view(), name="life-expense"),
    path("life/incomes/", views.IncomeListView.as_view(), name="life-incomes"),
    path("life/incomes/<uuid:pk>/", views.IncomeDetailView.as_view(), name="life-income"),
    path("life/budget/", views.BudgetView.as_view(), name="life-budget"),
    path("life/sleep/", views.SleepView.as_view(), name="life-sleep"),
    path("life/contacts/", views.ContactListView.as_view(), name="life-contacts"),
    path("life/contacts/<uuid:pk>/", views.ContactDetailView.as_view(), name="life-contact"),
    path("life/contacts/<uuid:pk>/touch/", views.ContactTouchView.as_view(), name="life-contact-touch"),
    path("life/spirit/", views.SpiritView.as_view(), name="life-spirit"),
    path("life/quran/", views.QuranView.as_view(), name="life-quran"),
]
