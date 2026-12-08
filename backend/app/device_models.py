from pydantic import BaseModel, Field


class DeviceCredentialsInput(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=12, max_length=256)


class DeviceProfileInput(BaseModel):
    profile_id: str


class DeviceServicesInput(BaseModel):
    services: dict[str, bool]


class DeviceRestartInput(BaseModel):
    duration_seconds: int = Field(default=2, ge=1, le=15)


class SecurityScenarioActivationInput(BaseModel):
    device_id: str
    configuration: dict = Field(default_factory=dict)


class SecurityScenarioDeviceInput(BaseModel):
    device_id: str


class SecurityScenarioActivationInput(BaseModel):
    device_id: str
    configuration: dict = Field(default_factory=dict)
