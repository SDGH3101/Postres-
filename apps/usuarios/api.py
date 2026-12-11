"""API REST de usuarios y perfiles (solo lectura salvo el propio perfil)."""
from django.db.models import Count, Sum
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.permissions import EsEmprendedor, EsDuenoOEmprendedor
from apps.usuarios.models import Cliente, Empleado, Emprendedor, Usuario
from apps.usuarios.serializers import (
    ClienteSerializer,
    EmpleadoSerializer,
    EmprendedorSerializer,
    UsuarioCreateSerializer,
    UsuarioSerializer,
)
from apps.usuarios.services import rendimiento_empleado


class UsuarioViewSet(viewsets.ModelViewSet):
    serializer_class = UsuarioSerializer
    permission_classes = [EsDuenoOEmprendedor]
    search_fields = ["nombre", "correo"]
    ordering_fields = ["id_usuario", "nombre", "registro"]
    ordering = ["id_usuario"]

    def get_serializer_class(self):
        if self.action == "create":
            return UsuarioCreateSerializer
        return UsuarioSerializer

    def get_queryset(self):
        usuario = self.request.user
        if getattr(usuario, "rol", None) == "emprendedor":
            return Usuario.objects.all()
        return Usuario.objects.filter(pk=usuario.pk)

    @action(detail=False, methods=["get"], url_path="yo")
    def yo(self, request):
        return Response(self.get_serializer(request.user).data)


class EmpleadoViewSet(viewsets.ModelViewSet):
    serializer_class = EmpleadoSerializer
    permission_classes = [EsEmprendedor]
    search_fields = ["usuario__nombre", "usuario__correo", "cargo"]
    ordering_fields = ["salario", "usuario__nombre"]
    ordering = ["-salario"]

    def get_queryset(self):
        return (
            Empleado.objects.select_related("usuario")
            .annotate(total_ventas=Count("ventas"), ingresos_generados=Sum("ventas__total"))
        )

    @action(detail=True, methods=["get"], url_path="rendimiento")
    def rendimiento(self, request, pk=None):
        empleado = self.get_object()
        data = rendimiento_empleado(empleado)
        return Response(
            {
                "empleado": data["empleado"].usuario.nombre,
                "total_ventas": data["total_ventas"],
                "ingresos": data["ingresos"],
                "promedio_venta": data["promedio_venta"],
                "ratio": data["ratio"],
                "dias_empresa": data["dias_empresa"],
            }
        )


class ClienteViewSet(viewsets.ModelViewSet):
    serializer_class = ClienteSerializer
    permission_classes = [EsEmprendedor]
    search_fields = ["usuario__nombre", "usuario__correo"]
    ordering = ["usuario__nombre"]
    queryset = Cliente.objects.select_related("usuario")


class EmprendedorViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = EmprendedorSerializer
    permission_classes = [EsEmprendedor]
    queryset = Emprendedor.objects.select_related("usuario")
