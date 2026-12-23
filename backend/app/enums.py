from enum import Enum


class DocumentStatus(Enum):
    """States -'UPLOADED', 'PROCESSING', 'COMPLETED', 'FAILED'
    """
    UPLOADED="UPLOADED"
    PROCESSING="PROCESSING"
    COMPLETED="COMPLETED"
    FAILED="FAILED"
