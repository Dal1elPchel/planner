from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, ValidationInfo, field_validator, model_validator


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def validate_text(cls, value: object) -> object:
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("Invalid text")
        return value


class PatchModel(InputModel):
    clearable: ClassVar[frozenset[str]] = frozenset()

    @classmethod
    def patch_schema(cls, schema: dict) -> None:
        """A missing field leaves the column unchanged. Only clearable fields accept null."""
        schema["minProperties"] = 1
        for field, attr in schema["properties"].items():
            if field not in cls.clearable and "anyOf" in attr:
                variants = [option for option in attr["anyOf"] if option.get("type") != "null"]
                if len(variants) == 1:
                    attr.pop("anyOf")
                    attr.pop("default", None)
                    attr.update(variants[0])

    model_config = ConfigDict(json_schema_extra=lambda schema, model: model.patch_schema(schema))

    @field_validator("*", mode="before")
    @classmethod
    def check_clear(cls, value: object, info: ValidationInfo) -> object:
        if value is None and info.field_name not in cls.clearable:
            raise ValueError("Field cannot be cleared")
        return value

    @model_validator(mode="after")
    def check_patch(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Provide at least one field")
        return self
