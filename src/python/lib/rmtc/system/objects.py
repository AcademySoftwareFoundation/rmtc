# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the RMTC Project

"""
Objects, data & property system
"""

import enum
import datetime
import uuid
import copy
import re

from rmtc.system import RMTCException, Broadcaster
from rmtc.system import Datetime, URI, Type, Version, Package, TypeName


class PropertyDirection(enum.IntEnum):

    INVALID = 0
    IN = 1
    OUT = 2

    def __repr__(self):
        return self.name.upper()


class PropertyMessage(enum.IntEnum):

    INVALID = 0
    UPDATED = 1
    ACCESSED = 2
    APPENDED = 3
    REMOVED = 5

    def __repr__(self):
        return self.name.upper()


class Unlocked:
    """Temporarily clear readonly flag on a property"""

    def __init__(self, prop):
        self._prop = prop
        self._readonly = prop.readonly

    def __enter__(self):
        self._prop.set_readonly(False)
        return self._prop

    def __exit__(self, exc_type, exc_val, exc_tb):
        self._prop.set_readonly(self._readonly)
        return False


class Immutable:
    def __init__(self, obj):
        self._obj = obj
        self._immutable = obj.is_immutable()

    def __enter__(self):
        self._obj.set_immutable(True)
        return self._obj

    def __exit__(self, exc_type, exc_val, exc_tb):
        self._obj.set_immutable(self._immutable)
        return False


class ObjectMessage(enum.IntEnum):

    INVALID = 0
    PROPERTY_ADDED = 1
    PROPERTY_UPDATED = 2
    PROPERTY_ACCESSED = 3
    APPENDED = 5
    REMOVED = 6
    LOCKED = 7
    UNLOCKED = 8

    def __repr__(self):
        return self.name.upper()


class PropertyContainer(enum.IntEnum):
    """
    Enumeration for property container types.

    Defines how properties store their values, either as single values
    or as arrays/lists of values. This determines the storage structure
    and access patterns for property data.
    """

    INVALID = 0
    VALUE = 1  # Property holds a single value
    ARRAY = 2  # Property holds a HOMOGENOUS list

    def __repr__(self):
        return self.name.upper()


# Convienience alias
IN = PropertyDirection.IN
OUT = PropertyDirection.OUT


class PropertyType(enum.IntEnum):
    """
    Enumeration for property data types.

    Defines the supported data types for object properties in the RMTC system.
    Each type corresponds to specific Python types and JSON formats,
    enabling type-safe property management and validation.
    """

    INVALID = 0
    BOOLEAN = 1
    INTEGER = 2
    NUMBER = 3
    STRING = 4
    DATETIME = 5  # ISO UTC timestamp
    OBJECT = 6  # object reference
    URI = 7  # file path or resource
    VERSION = 8  # version
    TYPE = 9  # class type - used for signatures
    PACKAGE = 10  # versioned package name
    ENUM = 11
    DICT = 12  # JSON dictionary string

    def __repr__(self):
        return self.name.upper()


class Property:
    """
    Object property with type safety and ownership semantics.

    The Property class represents a typed property of an RMTC object with
    support for single values or arrays & ownership relationships.
    It provides type validation, serialization
    hints, and lifecycle management for object properties.

    Properties can hold primitive types (strings, numbers, booleans) or
    object references with configurable ownership semantics. Array properties
    can contain multiple values of the same type.

    Note on mutablility:
    * POD Property values are immutable
    * Object propertes return back a mutable reference
    * Array accessors will return an unmanaged mutable list
    * Array elements are mutable & unmanaged

    Changing mutable properties are not managed or tracked by RMTC
    If you alter a mutable property value (e.g. appending to a list) then
    you need to mark the entity to update in the db

    TODO: make getting array values return a tuple to prevent unmanaged append/remove
    """

    def __init__(
        self,
        name,
        prop_type,
        obj,
        type_class=None,
        required=False,
        container=PropertyContainer.VALUE,
        member=True,
        valid_values=None,
        value=None,
        hidden=False,
        default=None,
        direction=PropertyDirection.IN,
        volatile=False,
        readonly=False,
        description=None,
    ):
        """Initialize Property with type and ownership configuration."""
        # get and check prop name
        if not Property.valid_name(name):
            raise RMTCException(f"Invalid prop name '{name}', must be alphanumeric")
        self._name = name
        self._type = prop_type
        self._type_class = type_class
        self._obj = obj
        self._value = None
        self._array = None
        self._required = required
        self._container = container
        self._member = member
        self._valid_values = valid_values
        self._hidden = hidden
        self._default = default
        self._direction = direction
        self._broadcaster = Broadcaster()
        self._volatile = volatile
        self._description = description

        # let construction set initial value
        self._readonly = False
        self.value = value
        self._readonly = readonly

    def __repr__(self):
        """Return string representation showing value or object references."""
        if self._container == PropertyContainer.VALUE:
            if self._type == PropertyType.OBJECT:
                return f"Obj:{id(self._value)}"
            return f"{self._value}"
        if self._type == PropertyType.OBJECT:
            return f"Objs:{[id(x.value) for x in self._array]}"
        return f"{self._array}"

    @classmethod
    def valid_name(cls, name):
        """
        Primarily prop name check - for safety
        [a-Z, 0-9, _]
        """
        return bool(re.match(r"^\w+$", name))

    @property
    def direction(self):
        return self._direction

    @property
    def broadcaster(self):
        return self._broadcaster

    @property
    def valid_values(self):
        return self._valid_values

    @property
    def required(self):
        """Get required flag."""
        return self._required

    @property
    def description(self):
        """Get string description."""
        return self._description

    @property
    def hidden(self):
        """Get required flag."""
        return self._hidden

    @property
    def volatile(self):
        """Get volatile semantics."""
        return self._volatile

    @property
    def readonly(self):
        """Get readonly flag - cannot be assigned after construction"""
        return self._readonly

    def set_readonly(self, value):
        self._readonly = value

    def is_readonly(self):
        return self.readonly

    def _check_readonly(self):
        """Guard for mutation paths - use Unlocked for explicit bypass"""
        if self._readonly:
            raise RMTCException(
                f"Read only property '{self._name} on {self._obj} cannot be changed"
            )

    @property
    def member(self):
        """Get ownership semantics."""
        return self._member

    @property
    def name(self):
        """Get property name."""
        return self._name

    @property
    def prop_type(self):
        """Get property data type."""
        return self._type

    @property
    def default(self):
        return self._default

    @property
    def type_class(self):
        """Get property obj type."""
        return self._type_class

    @property
    def container_type(self):
        """Get container type (VALUE or ARRAY)."""
        return self._container

    @property
    def obj(self):
        """Get owner object reference."""
        return self._obj

    def is_input(self):
        return self._direction in [PropertyDirection.IN]

    def is_output(self):
        return self._direction in [PropertyDirection.OUT]

    def is_value(self):
        """Check if property is a value."""
        return self._container == PropertyContainer.VALUE

    def is_array(self):
        """Check if property holds an array of values."""
        return self._container == PropertyContainer.ARRAY

    def is_member(self):
        return self.member

    def is_reference(self):
        return not self.member

    def is_volatile(self):
        return self.volatile

    def is_hidden(self):
        return self.hidden

    def is_required(self):
        return self.required

    def is_object(self):
        return self._type == PropertyType.OBJECT

    def is_referenced_object(self):
        """Check if property references an object it doesn't own."""
        return self._type == PropertyType.OBJECT and self.is_reference()

    def is_member_object(self):
        """Check if this is an owned child object property."""
        return self._type == PropertyType.OBJECT and self.is_member()

    def duplicate(self):
        """
        Create a copy of this property.

        This is 'near-deep' copy of RMTC objects as we duplicate all the
        persistent property information only - anything that is not an exposed
        property is ignored, this allows objects to hold large volatile data
        such as torch models or datasets which are discarded on duplicate
        """
        new_prop = Property(
            name=self.name,
            prop_type=self.prop_type,
            obj=self.obj,
            type_class=self.type_class,
            container=self.container_type,
            required=self.required,
            member=self.member,
            valid_values=self.valid_values,
            hidden=self.hidden,
            default=self.default,
            direction=self.direction,
            volatile=self.volatile,
            readonly=self.readonly,
        )

        # deep copy member data over
        with Unlocked(new_prop):
            if self.is_member():
                if self.is_object():
                    new_value = None
                    if self.is_array():
                        new_value = [item.duplicate() for item in self.array_value]
                    elif self.value is not None:
                        new_value = self.value.duplicate()
                    new_prop.value = new_value
                else:
                    new_prop.value = copy.deepcopy(self.value)
            else:
                new_prop.value = self.value

        return new_prop

    def _convert(self, value, prop_type=None):
        """
        Convert input value to the property's data type.

        Performs type-safe conversion of input values to match the property's
        declared data type, preventing type drift through assignment errors.
        Handles None values with appropriate defaults for each type.
        """
        if prop_type is None:
            prop_type = self.prop_type

        # immutable types

        if prop_type == PropertyType.BOOLEAN:
            if value is not None:
                return bool(value)
            if self.default is not None:
                return self.default
            return bool()

        if prop_type == PropertyType.INTEGER:
            if value is not None:
                return int(value)
            if self.default is not None:
                return self.default
            return int()

        if prop_type == PropertyType.NUMBER:
            if value is not None:
                return float(value)
            if self.default is not None:
                return self.default
            return float()

        if prop_type == PropertyType.STRING:
            if isinstance(value, datetime.datetime):
                return value.isoformat()
            if value is not None:
                return str(value)
            if self.default is not None:
                return str(self.default)
            return str()

        if prop_type == PropertyType.DICT:
            if isinstance(value, dict):
                return value
            if value is not None:
                return dict(value)
            if self.default is not None:
                return dict(self.default)
            return {}

        if prop_type == PropertyType.ENUM:
            if isinstance(value, enum.IntEnum):
                return value
            if isinstance(value, int):
                return self._type_class(value)
            if isinstance(value, str):
                index = list(self._type_class).index(self._type_class[value])
                return self._type_class(index)
            if self.default is not None:
                return self.default
            if value is None:
                return self._type_class(self._type_class(0))

        if prop_type == PropertyType.DATETIME:
            if isinstance(value, Datetime):
                return value
            if isinstance(value, datetime.datetime):
                # HACK : upcast via the ISO string
                return Datetime(value.isoformat())
            if isinstance(value, str):
                return Datetime(value)
            if self.default is not None:
                return self.default
            return Datetime()

        # mutable types - copy required

        if prop_type == PropertyType.VERSION:
            if isinstance(value, Version):
                return value
            if isinstance(value, str):
                return Version(value)
            if self.default is not None:
                return copy.copy(self.default)
            return Version()

        if prop_type == PropertyType.URI:
            if isinstance(value, URI):
                return value
            if isinstance(value, str):
                return URI(value)
            if self.default is not None:
                return self.default
            return URI()

        if prop_type == PropertyType.PACKAGE:
            if isinstance(value, Package):
                return value
            if isinstance(value, str):
                return Package(value)
            if self.default is not None:
                return copy.copy(self.default)
            return Package()

        if prop_type == PropertyType.TYPE:
            if isinstance(value, Type):
                return value
            if isinstance(value, TypeName):
                return Type(type_name=value)
            if isinstance(value, str):
                type_name = TypeName(string=value)
                return Type(type_name=type_name)
            if isinstance(value, type):
                return Type(type_class=value)
            if self.default is not None:
                return copy.copy(self.default)
            return Type()

        if prop_type == PropertyType.OBJECT:
            if value is not None and not isinstance(value, Object):
                raise RMTCException(
                    cause=f"Reference {self.obj.name}.{self.name} must be assigned Object"
                )
            return value

        raise RMTCException(cause="Invalid conversion")

    def set_to_default(self):
        if self.default is not None:
            self.value = self.default

    def append(self, value):
        """Add a value to array property and notify listeners."""
        self._check_readonly()
        # if value is None:
        #     raise RMTCException(f"Cannot add None to property {self}")
        if self._container == PropertyContainer.VALUE:
            raise RMTCException(f"Cannot append to value property {self}")

        self._broadcaster(PropertyMessage.ACCESSED, self)
        self._array.append(self._convert(value))
        self._broadcaster(PropertyMessage.APPENDED, value)
        self._broadcaster(PropertyMessage.UPDATED, self)

    def remove(self, value):
        """Remove a value from array property and notify listeners."""
        self._check_readonly()
        if value is None:
            raise RMTCException(f"Cannot remove None from property {self}")
        if self._container == PropertyContainer.VALUE:
            raise RMTCException(f"Cannot remove from value property {self}")

        self._broadcaster(PropertyMessage.ACCESSED, self)
        if value in self._array:
            self._array.remove(value)
        self._broadcaster(PropertyMessage.REMOVED, value)
        self._broadcaster(PropertyMessage.UPDATED, self)

    def __len__(self):
        """Return length of property values."""
        self._broadcaster(PropertyMessage.ACCESSED, self)

        if self._container == PropertyContainer.ARRAY:
            return len(self._array)
        return 1

    def __setitem__(self, index, value):
        """Set array item at index and notify listeners if changed."""
        self._check_readonly()
        self._broadcaster(PropertyMessage.ACCESSED, self)

        if self._container == PropertyContainer.ARRAY:
            if self._array[index] != value:
                self._array[index] = value
                self._broadcaster(PropertyMessage.UPDATED, self)
        else:
            if index > 0:
                raise RMTCException(
                    f"Cannot set none-zero index on value property {self}"
                )
            if self._value != value:
                self._value = self._convert(value)
                self._broadcaster(PropertyMessage.UPDATED, self)

    def __getitem__(self, index):
        """Get array item at index."""
        self._broadcaster(PropertyMessage.ACCESSED, self)

        if self._container == PropertyContainer.ARRAY:
            return self._array[index]
        if index > 0:
            raise RMTCException(f"Cannot set none-zero index on value property {self}")
        return self._value

    @property
    def value(self):
        """Get the property value based on container type."""
        self._broadcaster(PropertyMessage.ACCESSED, self)

        result = None
        if self._container == PropertyContainer.ARRAY:
            result = self._array
        if self._container == PropertyContainer.VALUE:
            result = self._value
        return result

    def get_array_value(self, notify=True):
        """Get the property value always as an array"""
        if notify:
            self._broadcaster(PropertyMessage.ACCESSED, self)

        if self._container == PropertyContainer.ARRAY:
            return self._array
        if self._value is not None:
            return [self._value]
        return []

    @property
    def array_value(self):
        return self.get_array_value()

    @array_value.setter
    def array_value(self, value):
        """Set the property value always as an array"""
        if self._container == PropertyContainer.ARRAY:
            self.value = value
        else:
            if len(value) > 0:
                self.value = value[0]
            else:
                self.value = None

    @value.setter
    def value(self, value):
        """
        Set property value with type conversion and change notification.

        Converts the input value to the property's data type and notifies
        the owner object of the change. For array properties, replaces
        the entire array with converted values.
        """

        self._check_readonly()

        # cannot assign immutable objects values
        if self._obj.is_immutable() and not self._volatile:
            raise RMTCException(
                f"Non volatile property {self} attempting to be changed on immutable  {self._obj}"
            )

        if self._readonly:
            raise RMTCException(f"Property {self} is read-only.")

        # convert MUST succeed
        if self._container == PropertyContainer.ARRAY:
            if self._array == value:
                return
            if (
                value is not None
                and not isinstance(value, list)
                and not isinstance(value, tuple)
            ):
                raise RMTCException(
                    f"Must assign list or tuple value to {self.name}, got {value}"
                )
            self._array = []
            if value is not None:
                for v in value:
                    v = self._convert(v)
                    # if v is None:
                    #     raise RMTCException(f"Cannot add None to property {self}")
                    self._array.append(self._convert(v))

            # if it's a member assign parent
            if value is not None and self.is_member_object():
                for item in value:
                    if item is None:
                        continue
                    item.parent = self._obj

        elif self._container == PropertyContainer.VALUE:
            if self._value == value:
                return
            v = self._convert(value)
            self._value = v

            # if it's a member assign parent
            if value is not None and self.is_member_object():
                value.parent = self._obj

        # notify
        self._broadcaster(PropertyMessage.UPDATED, self)

    def set(self, value, idx=0):
        """Lambda acceptable assignment method"""
        if self.is_array():
            self[idx] = value
        else:
            self.value = value

    def get(self, idx=0):
        """Symmetry to set"""
        if self.is_array():
            return self.value[idx]
        return self.value


class Appender:
    """
    Helper class for synthetic add_xxxx() methods with change notification.

    The Appender class provides a callable interface that mimics
    synthetic add methods for array properties. When called, it appends
    items to the specified property and triggers change notifications
    to maintain object consistency and observer patterns.

    This class enables dynamic method generation for property manipulation
    while ensuring proper change tracking and notification propagation.
    """

    def __init__(self, data, prop_name):
        """Initialize the Appender with owner object and property name."""
        self._data = data
        self._prop_name = prop_name

    def __call__(self, *args, **kwargs):
        """
        Append items to the property and notify listeners."""
        prop = self._data[self._prop_name]
        if not isinstance(args[0], list):
            raise RMTCException(
                f"None list value {args[0]} being added to list property {self._prop_name}"
            )
        for item in args[0]:
            prop.append(item)


class Remover:
    """
    Helper class for synthetic remove_xxxx() methods with change notification.

    The Remover class provides a callable interface that mimics
    synthetic remove methods for array properties. When called, it removes
    items from the specified property and triggers change notifications
    to maintain object consistency and observer patterns.

    This class enables dynamic method generation for property manipulation
    while ensuring proper change tracking and notification propagation.
    """

    def __init__(self, data, prop_name):
        """Initialize the Remover with owner object and property name."""
        self._data = data
        self._prop_name = prop_name

    def __call__(self, *args, **kwargs):
        """Remove items from the property and notify listeners."""
        prop = self._data[self._prop_name]
        for item in args[0]:
            prop.remove(item)


class Data:
    """
    Abstract base class for property-based data containers with change notification.

    The Data class provides a foundation for objects that manage typed properties
    with automatic change notification, parent-child relationships, and dynamic
    method generation. It supports both primitive and object properties with
    configurable ownership semantics.

    Data and Object form the member variables and method functions respectively.
    They are distinct to allow for dependency injection like approaches.

    Properties can be accessed using Pythonic syntax (obj.property_name) and
    support automatic generation of add_xxx() and remove_xxx() methods for
    array properties. The class maintains listener patterns for property
    change notifications and enforces type safety through property conversion.
    """

    def __init__(self):
        """Initialize Data container with optional property initialization."""
        self._properties = {}
        self._immutable = False

    def is_immutable(self):
        return self._immutable

    def set_immutable(self, value):
        self._immutable = value

    def __repr__(self):
        """Return string representation showing object ID and properties."""
        return f"{id(self)}: {str(self._properties)}"

    def __setattr__(self, name, value):
        """
        Set property value using Pythonic syntax with type conversion.

        Intercepts attribute assignment for non-internal properties and
        delegates to the property's type-safe value setter.
        """
        if not name.startswith("_"):  # ignore internals
            if (
                name in self._properties.keys()
            ):  # pylint: disable=consider-iterating-dictionary
                prop = self._properties[name]
                prop.value = value
                return
        super(Data, self).__setattr__(name, value)

    def __getattr__(self, name):
        """
        Get property value or create dynamic methods using Pythonic syntax.

        Provides access to property values and generates synthetic add_xxx()
        and remove_xxx() methods for array properties. Returns None for
        non-existent properties.
        """
        if not name.startswith("_"):  # ignore internals
            if name.startswith("add_"):
                return Appender(data=self, prop_name=name.removeprefix("add_"))
            if name.startswith("remove_"):
                return Remover(data=self, prop_name=name.removeprefix("remove_"))
            if (
                name in self._properties.keys()
            ):  # pylint: disable=consider-iterating-dictionary
                return self._properties[name].value
        return None

    @property
    def properties(self):
        """Get the internal property mapping dictionary."""
        return self._properties

    def merge(self, other):
        """Add all the properties of the other data structure."""
        self._properties |= other.properties

    def clear(self):
        """Clear all properties and reset internal caches."""
        self._properties = {}

    def remove_property(self, prop):
        if prop in self._properties.value():
            self._properties.remove(prop.name)

    def add_property(
        self,
        name,
        type_class,
        value=None,
        member=True,
        direction=PropertyDirection.IN,
        required=False,
        valid_values=None,
        hidden=False,
        default=None,
        volatile=False,
        readonly=False,
        description=None,
    ):
        """
        Add a typed property to the object with automatic type introspection.

        Creates a new property with type safety, change notification, and
        relationship management. Supports both primitive types and object
        references with configurable ownership semantics.

        The method introspects class types to determine the appropriate
        PropertyType and container type. List types create array properties,
        while single types create value properties.
        """

        # get and check prop name
        if not Property.valid_name(name):
            raise RMTCException(f"Insecure prop name {name}, must be alphanumeric")

        # skip
        if self.is_immutable():
            raise RMTCException("Can't add properties to immutable data")

        container = PropertyContainer.VALUE
        prop_type = None

        # check default
        if default is not None:
            if isinstance(default, list):
                if not issubclass(default[0].__class__, type_class[0]):
                    raise RMTCException(
                        f"Default for property {name} is not a derived class of it's type"
                    )
            else:
                if not issubclass(default.__class__, type_class):
                    raise RMTCException(
                        f"Default for property {name} is not a derived class of it's type"
                    )

        # check for lists
        if isinstance(type_class, list):
            container = PropertyContainer.ARRAY
            type_class = type_class[0]
        else:
            container = PropertyContainer.VALUE

        # is POD or an object
        if type_class is str:
            prop_type = PropertyType.STRING
        elif type_class is int:
            prop_type = PropertyType.INTEGER
        elif type_class is bool:
            prop_type = PropertyType.BOOLEAN
        elif type_class is float:
            prop_type = PropertyType.NUMBER
        elif type_class is dict:
            prop_type = PropertyType.DICT
        elif type_class is Datetime:
            prop_type = PropertyType.DATETIME
        elif type_class is URI:
            prop_type = PropertyType.URI
        elif type_class is Type:
            prop_type = PropertyType.TYPE
        elif type_class is Package:
            prop_type = PropertyType.PACKAGE
        elif type_class is Version:
            prop_type = PropertyType.VERSION
        elif issubclass(type_class, enum.IntEnum):
            prop_type = PropertyType.ENUM
            valid_values = [item.value for item in type_class]
        else:
            prop_type = PropertyType.OBJECT

        # required properties can't be objects
        # this may cause an issue on store create
        if required and prop_type == PropertyType.OBJECT:
            raise RMTCException(
                f"Can't create a required object property {self.name}.{name}"
            )

        # create value
        if value is None:
            if container == PropertyContainer.ARRAY:
                value = []
            else:
                if prop_type == PropertyType.OBJECT:
                    value = None if default is None else default
                elif prop_type == PropertyType.DATETIME:
                    value = Datetime() if default is None else default
                elif prop_type == PropertyType.VERSION:
                    value = Version("1.0.0") if default is None else default
                elif prop_type == PropertyType.ENUM:
                    value = 0 if default is None else default
                else:
                    value = type_class() if default is None else default

        existing = self._properties.get(name)
        if existing is not None and existing.readonly:
            raise RMTCException(
                f"Cannot redeclare readonly property '{name}' on '{self.name}'"
            )

        # create and add
        prop = Property(
            name=name,
            prop_type=prop_type,
            type_class=type_class,
            obj=self,
            container=container,
            required=required,
            member=member,
            valid_values=valid_values,
            hidden=hidden,
            default=default,
            direction=direction,
            volatile=volatile,
            readonly=readonly,
            description=description,
        )
        self._properties[name] = prop  # overrides

        # HACK : set value at last minute - after property is created, fixes notification issues
        with Unlocked(prop):
            prop.value = value
        return prop

    def duplicate(self):
        """Create a duplicate with copied properties but no state information."""
        data = Data()
        for key, value in self._properties.items():
            data.properties[key] = value.duplicate()
        return data

    def __getitem__(self, key):
        """Get property by name using dictionary syntax."""
        if key not in self._properties:
            raise RMTCException(
                f"Bad key '{key}' not found in: {self._properties.keys()}"
            )
        return self._properties[key]

    def __setitem__(self, key, value):
        """Set property by name using dictionary syntax."""
        if key not in self._properties:
            raise RMTCException(
                f"Bad key '{key}' not found in: {self._properties.keys()}"
            )
        self._properties[key].value = value


class UUID4:
    def generate(self):
        return str(uuid.uuid4())


class Object:

    _reserved_names = [
        "data",
        "parent",
        "obj_id",
        "broadcaster",
        "type_class",
        "properties",
    ]
    _id_generator = UUID4()
    _namer = None

    """
    Abstract base class for property-based objects with dynamic composition.

    Objects defer attributes to their Data instance - allowing for python like
    syntax to access serialisable properties.

    The Object class serves as a proxy that defers property operations to a
    dynamically composed Data object while preserving the derived type identity.
    It provides a unified interface for typed properties, change notification,
    parent-child relationships, and object lifecycle management.

    Objects automatically generate unique IDs, support execution context
    management, and provide introspection capabilities for serialization
    and factory instantiation. The class maintains bidirectional parent-child
    relationships and supports both deep and shallow copying semantics.
    """

    def __init__(self, name=None, obj_id=None, data=None):
        """Initialize Object with name, data container, and properties."""

        # create data
        if data is None:
            data = Data()
        self._data = data
        self._parent = None
        self._broadcaster = Broadcaster()
        self._locked = False

        if name is None:
            name = self.__class__.__name__
        self.add_property("name", str, name, required=True)

        # ID
        if obj_id is None:
            if Object._id_generator is None:
                raise RMTCException("ID generator is None - internal error")
            obj_id = Object._id_generator.generate()
        self._obj_id = obj_id

    def __eq__(self, other):
        """Objects are the same IF they share the UUID"""
        if not isinstance(other, Object):
            return NotImplemented
        if other is None:
            return False
        return self._obj_id == other._obj_id

    def __hash__(self):
        return hash(self._obj_id)

    @classmethod
    def set_id_generator(cls, id_generator):
        cls._id_generator = id_generator

    @classmethod
    def set_namer(cls, namer):
        """Install a process-wide namer: a callable taking an object, returning a name"""
        cls._namer = namer

    def default_name(self):
        """
        The entrypoint for assigning a name to this object if the user does not
        provide one.
        """
        if Object._namer is not None:
            return Object._namer(self)
        return self.builtin_name()

    def builtin_name(self):
        """
        The default builtin name to use for this object when no namer exists to
        override it.
        """
        return self.__class__.__name__

    @property
    def type_class(self):
        return self.__class__

    @property
    def obj_id(self):
        """Get the unique object identifier."""
        return self._obj_id

    @obj_id.setter
    def obj_id(self, value):
        """Override the ID."""
        self._obj_id = value

    @property
    def key(self):
        """
        Object ID is the key in general
        """
        return self._obj_id

    @property
    def parent(self):
        return self._parent

    @parent.setter
    def parent(self, value):
        # HACK : this keeps failing, isn't terminal, but indicates a problem
        # if self._parent is not None:
        #     raise RMTCException(
        #         f"Cannot re-parent {self} from {self._parent} under {value}"
        #     )
        self._parent = value

    def lock(self):
        """
        Some basic race condition locking
        """
        if not self._locked:
            self._locked = True
            self._broadcaster(ObjectMessage.LOCKED, self)

    def unlock(self):
        """
        Some basic race condition locking
        """
        if self._locked:
            self._locked = False
            self._broadcaster(ObjectMessage.UNLOCKED, self)

    def __repr__(self):
        """Return string representation using object name."""
        return f"{self._obj_id}"

    def is_immutable(self):
        return self._data.is_immutable()

    def set_immutable(self, value):
        self._data.set_immutable(value)

    def merge_properties(self, other):
        """
        Merge in the object data contents
        This enables sophisticated object construction
        you can make a composite class that uses a same singular data property store.

        TorchModel(track.Model):
            def __init__():
                trainable = TorchTrainable()
                inferrable = TorchInferrable()
                super().__init__()
                self.merge(trainable)
                self.merge(inferrable)

        Post init, TorchModel instance now uses a single data structure made up of all the elements
        of the trainable and inferrable.

        Maybe useful - seemed cool at the time
        """
        self._data.merge(other.data)

    @property
    def data(self):
        """Get the internal data container."""
        return self._data

    @data.setter
    def data(self, value):
        """Get the internal data container."""
        self._data = value

    @property
    def properties(self):
        """Get the properties dictionary from data container."""
        return self._data.properties

    def clear_properties(self):
        """Clear all properties from the data container."""
        self._data.clear()

    def get_property(self, name):
        """Get property by name."""
        if name in self._data.properties:
            return self._data[name]
        return None

    def set_properties(self, **kwargs):
        """Set all properties via kwargs"""
        for key, value in kwargs.items():
            self._data[key] = value

    def get_objects(self):
        return self.get_referenced_objects() + self.get_member_objects()

    def get_referenced_objects(self):
        """
        Get referenced object
        """
        objs = []
        for prop in self.properties.values():
            if prop.is_referenced_object():
                # HACK: don't notify to JIT, as we don't want to pull everything
                values = prop.get_array_value(notify=False)
                for obj in values:
                    if obj is not None:
                        objs.append(obj)
        return objs

    def get_member_objects(self):
        objs = []
        for prop in self.properties.values():
            if prop.is_member_object():
                if self.requires_sync() and not prop.required:
                    continue
                for obj in prop.array_value:
                    if obj is not None:
                        objs.append(obj)
        return objs

    def remove_property(self, prop):
        self._data.remove_property(prop)

    def add_property(
        self,
        name,
        type_class,
        value=None,
        member=True,
        direction=PropertyDirection.IN,
        required=False,
        valid_values=None,
        hidden=False,
        default=None,
        volatile=False,
        readonly=False,
        description=None,
    ):
        """
        Add a typed property to the object.

        Delegates to the internal data container for property creation
        with type introspection and relationship management.
        """
        if name in Object._reserved_names:
            raise RMTCException(f"Cannot use reserved property name: {name}")
        prop = self._data.add_property(
            name=name,
            type_class=type_class,
            value=value,
            required=required,
            member=member,
            direction=direction,
            valid_values=valid_values,
            hidden=hidden,
            default=default,
            volatile=volatile,
            readonly=readonly,
            description=None,
        )
        prop.broadcaster.add(
            PropertyMessage.ACCESSED, lambda prop: self.property_accessed(prop)
        )
        prop.broadcaster.add(
            PropertyMessage.UPDATED, lambda prop: self.property_updated(prop)
        )
        self._broadcaster(ObjectMessage.PROPERTY_ADDED, prop)
        return prop

    def __setattr__(self, name, value):
        """Set attribute with property delegation for non-internal names."""
        if not name.startswith("_"):
            if name in self._data.properties:
                self._data.__setattr__(name, value)
                return
        super(Object, self).__setattr__(name, value)
        return

    def __getattr__(self, name):
        """Get attribute with property delegation for non-internal names."""
        if not name.startswith("_"):
            return self._data.__getattr__(name)
        return None

    def __getitem__(self, key):
        """Get property by key using dictionary syntax."""
        return self._data[key]

    def __setitem__(self, key, value):
        """Set property by key using dictionary syntax."""
        self._data[key] = value

    def property_accessed(self, prop):

        # broadcast
        self._broadcaster(ObjectMessage.PROPERTY_ACCESSED, self)

    def property_updated(self, prop):

        # broadcast
        self._broadcaster(ObjectMessage.PROPERTY_UPDATED, self)

    @property
    def broadcaster(self):
        return self._broadcaster

    def duplicate(self):
        """
        Create a duplicate object with appropriate copying semantics.

        Performs duplication based on property types: objects are deep
        copied while references are shallow copied. Creates a new instance
        of the same class with duplicated data container.
        """
        # this performs an appropriate duplication depending on the property
        # objects are deep copied, refs are shallow copied
        new_obj = self.__class__()
        new_data = self.data.duplicate()
        new_obj.data = new_data
        return new_obj


class Objects:
    """
    This objects manager is the DOM for the local process and stores
    cached versions of the root items in RMTC.

    This is currently a naive implemenetation with performance issues.
    """

    def __init__(self):
        """Initialize the DOM manager with empty collections."""
        self._key_map = {}
        self._id_map = {}
        self._objects = set()

    def __repr__(self):
        name = f"{self.__class__.__module__}.{self.__class__.__name__}"
        return f"{name} - ({len(self._objects)})"

    def clear(self):
        """Clear all stored objects from all collections."""
        self._key_map = {}
        self._id_map = {}
        self._objects = set()

    def __getitem__(self, key):
        """
        Should be able to retrive an object by it's unique key
        OR it's ID
        """
        if key in self._key_map:
            return self._key_map[key]
        if key in self._id_map:
            return self._id_map[key]
        return None

    def __contains__(self, key):
        if key in self._key_map:
            return True
        if key in self._id_map:
            return True
        return False

    def add(self, objects, add_refs=True):
        """Add objects to appropriate collections based on their entity type."""

        added = []

        for obj in objects:

            # quick checks
            if obj is None:
                raise RMTCException("Invalid object being added to DOM")
            if obj.obj_id is None:
                raise RMTCException(f"Invalid id on {obj}")
            if obj.key is None:
                raise RMTCException(f"Invalid key on {obj}")
            if obj.key in self:
                continue

            # add to return list
            added.append(obj)

            # update maps - this ends up storing every entity
            # key and id are possibly different and we must
            # prevent duplicated keys - so we have 2 maps
            self._key_map[obj.key] = obj
            self._id_map[obj.obj_id] = obj

            # recurse to the references
            if add_refs:
                if not obj.requires_sync():
                    self.add(obj.get_referenced_objects())

        # update list cache
        self._objects = set(self._key_map.values())

        return added

    def remove(self, objects, remove_refs=False):
        """Remove objects to appropriate collections based on their entity type."""
        # TODO: replace with type enum
        removed = []
        for obj in objects:

            # quick checks
            if obj is None:
                raise RMTCException("Invalid object being added")
            if obj.key is None:
                raise RMTCException(f"Invalid id on {obj}")
            if obj.key not in self._key_map:
                continue

            # add to return list
            removed.append(obj)

            # update internal storage
            del self._key_map[obj.key]
            del self._id_map[obj.obj_id]
            self._objects = list(self._key_map.values())

            # recurse to the references
            if remove_refs:
                if not obj.requires_sync():
                    self.remove(obj.get_referenced_objects())

        return removed

    def get(self, recurse=False):
        objs = set(self._objects)
        if recurse:
            objs.update(self._get_references(objs))
        return tuple(objs)

    def _get_references(self, entities):
        objs = set()
        for obj in entities:
            references = obj.get_referenced_objects()
            objs.update(references)
            objs.update(self._get_references(references))
        return objs

    def is_empty(self):
        return len(self._objects) == 0
