"""Roles, permissions and which role holds which permission (FR-19, UC-19).

Main rule: anything that is not granted in role_permissions.csv is denied.
"""
from dataclasses import dataclass
from typing import List, Optional, Tuple

from models.csv_store import DataSourceError, read_rows, write_rows

# From narrowest to widest. A wider scope covers the narrower ones.
SCOPES = ["OWN", "ADVISEES", "DEPARTMENT", "ALL"]

ROLE_PERMISSIONS_FILE = "role_permissions.csv"


@dataclass
class Role:
    role_code: str
    role_name: str
    description: str


@dataclass
class Permission:
    permission_id: int
    resource: str
    action: str
    scope: str
    description: str

    @property
    def label(self) -> str:
        # example: "gpa / view (OWN)"
        return self.resource + " / " + self.action + " (" + self.scope + ")"

    @property
    def is_manage_access(self) -> bool:
        return self.resource == "access_control" and self.action == "manage"


@dataclass
class RolePermission:
    role: Role
    permission: Permission


class PermissionChangeError(Exception):
    """A grant or removal was refused. The message tells the administrator why."""


class AccessControlModel:
    def __init__(self, data_dir: str) -> None:
        self.data_dir = data_dir

    # ================= reading =================

    def get_all_roles(self) -> List[Role]:
        roles = []
        try:
            for row in read_rows(self.data_dir, "roles.csv"):
                role = Role(
                    role_code=row["role_code"].strip().upper(),
                    role_name=row["role_name"].strip(),
                    description=(row.get("description") or "").strip(),
                )
                roles.append(role)
        except (KeyError, AttributeError) as error:
            raise DataSourceError("roles.csv has a missing column") from error
        return roles

    def get_all_permissions(self) -> List[Permission]:
        permissions = []
        try:
            for row in read_rows(self.data_dir, "permissions.csv"):
                scope = row["scope"].strip().upper()
                if scope not in SCOPES:
                    raise DataSourceError("Unknown scope in permissions.csv: " + scope)
                permission = Permission(
                    permission_id=int(row["permission_id"]),
                    resource=row["resource"].strip().lower(),
                    action=row["action"].strip().lower(),
                    scope=scope,
                    description=(row.get("description") or "").strip(),
                )
                permissions.append(permission)
        except (KeyError, ValueError, AttributeError) as error:
            raise DataSourceError("permissions.csv has a missing column or a bad value") from error
        return permissions

    def find_role(self, role_code: str) -> Optional[Role]:
        role_code = (role_code or "").strip().upper()
        for role in self.get_all_roles():
            if role.role_code == role_code:
                return role
        return None

    def find_permission(self, permission_id: int) -> Optional[Permission]:
        for permission in self.get_all_permissions():
            if permission.permission_id == permission_id:
                return permission
        return None

    def get_role_permissions(self) -> List[RolePermission]:
        """Every valid role-permission pair, sorted by role and permission id."""
        roles = {}
        for role in self.get_all_roles():
            roles[role.role_code] = role

        permissions = {}
        for permission in self.get_all_permissions():
            permissions[permission.permission_id] = permission

        result = []
        for role_code, permission_id in self.read_pairs():
            # A row that points to an unknown role or permission grants nothing.
            if role_code in roles and permission_id in permissions:
                result.append(RolePermission(roles[role_code], permissions[permission_id]))

        result.sort(key=lambda item: (item.role.role_code, item.permission.permission_id))
        return result

    def find_allowed_scope(self, role_code: str, resource: str, action: str) -> Optional[str]:
        """The widest scope this role holds for the resource and action, or None (= denied)."""
        best_scope = None
        for item in self.get_role_permissions():
            if item.role.role_code != role_code.upper():
                continue
            if item.permission.resource != resource.lower():
                continue
            if item.permission.action != action.lower():
                continue

            scope = item.permission.scope
            if best_scope is None or SCOPES.index(scope) > SCOPES.index(best_scope):
                best_scope = scope
        return best_scope

    # ================= changing =================

    def give_permission_to_role(self, role_code: str, permission_id: int) -> RolePermission:
        role, permission = self.find_role_and_permission(role_code, permission_id)
        pairs = self.read_pairs()
        new_pair = (role.role_code, permission.permission_id)

        if new_pair in pairs:
            raise PermissionChangeError(role.role_name + " already has the permission " + permission.label + ".")

        pairs.append(new_pair)
        self.save_pairs(pairs)
        return RolePermission(role, permission)

    def take_permission_from_role(self, role_code: str, permission_id: int) -> RolePermission:
        role, permission = self.find_role_and_permission(role_code, permission_id)
        pairs = self.read_pairs()
        old_pair = (role.role_code, permission.permission_id)

        if old_pair not in pairs:
            raise PermissionChangeError(role.role_name + " does not have the permission " + permission.label + ".")

        pairs.remove(old_pair)

        # Never remove the last way to manage access, or every administrator is locked out.
        if permission.is_manage_access and not self.someone_can_manage_access(pairs):
            raise PermissionChangeError(
                "This is the last mapping that allows managing access control. "
                "Removing it would lock every administrator out."
            )

        self.save_pairs(pairs)
        return RolePermission(role, permission)

    # ================= helpers =================

    def find_role_and_permission(self, role_code: str, permission_id: int) -> Tuple[Role, Permission]:
        role = self.find_role(role_code)
        if role is None:
            raise PermissionChangeError("Unknown role: " + repr((role_code or "").strip().upper()) + ".")

        permission = self.find_permission(permission_id)
        if permission is None:
            raise PermissionChangeError("Unknown permission: " + repr(permission_id) + ".")

        return role, permission

    def someone_can_manage_access(self, pairs: List[Tuple[str, int]]) -> bool:
        for role_code, permission_id in pairs:
            role = self.find_role(role_code)
            permission = self.find_permission(permission_id)
            if role is not None and permission is not None and permission.is_manage_access:
                return True
        return False

    def read_pairs(self) -> List[Tuple[str, int]]:
        """The rows of role_permissions.csv as (role_code, permission_id) pairs, without repeats."""
        pairs = []
        try:
            for row in read_rows(self.data_dir, ROLE_PERMISSIONS_FILE):
                pair = (row["role_code"].strip().upper(), int(row["permission_id"]))
                if pair not in pairs:
                    pairs.append(pair)
        except (KeyError, ValueError, AttributeError) as error:
            raise DataSourceError(ROLE_PERMISSIONS_FILE + " has a missing column or a bad value") from error
        return pairs

    def save_pairs(self, pairs: List[Tuple[str, int]]) -> None:
        rows = []
        for role_code, permission_id in pairs:
            rows.append({"role_code": role_code, "permission_id": str(permission_id)})
        write_rows(self.data_dir, ROLE_PERMISSIONS_FILE, ["role_code", "permission_id"], rows)
