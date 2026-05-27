"""
Compatibility wrapper for broker access.

The live path should use a local Rithmic .NET bridge process that wraps the
official R | API+.NET package bundled in this repo.
"""

from rithmic_dotnet_adapter import RithmicDotNetBridgeAdapter


class RithmicClient(RithmicDotNetBridgeAdapter):
    pass
