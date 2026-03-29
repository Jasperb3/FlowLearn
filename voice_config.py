"""
Voice effects configuration system for Kokoro TTS.
Provides configurable voice processing chains and settings.
"""
from dataclasses import dataclass
from typing import Optional, Dict, Any
from pathlib import Path
import json
from voice_effects import VoiceChain

@dataclass
class VoiceConfig:
    """Configuration for voice processing."""
    # Voice and model settings
    voice: str = "af_heart"
    accent: str = "a"  # 'a' for American, 'b' for British
    ollama_model: str = "mistral-small3.2"
    
    # Effects settings
    default_chain: VoiceChain = "ai_assistant"
    use_smart_selection: bool = True  # Auto-select chain based on content
    
    # Per-step model overrides (fall back to ollama_model when None)
    enhancement_model: Optional[str] = None
    probing_model: Optional[str] = None
    synthesis_model: Optional[str] = None

    # Provider settings
    provider: str = "ollama"
    enhancement_provider: Optional[str] = None   # falls back to provider
    probing_provider: Optional[str] = None        # falls back to provider
    synthesis_provider: Optional[str] = None      # falls back to provider
    provider_configs: Optional[Dict[str, Dict[str, Any]]] = None  # custom provider definitions

    # Custom effects chain (list of effect descriptors)
    custom_chain: Optional[list] = None

    # Archive processed audio to outputs/ after playback
    save_audio: bool = False

    # Audio processing settings
    enable_compression: bool = True  # Use FFmpeg compression
    enable_effects: bool = True      # Apply pedalboard effects
    
    # Output settings
    output_format: str = "mp3"
    keep_intermediate_files: bool = False  # Keep raw WAV and compressed files
    
    # Chain-specific overrides
    chain_overrides: Dict[str, Dict[str, Any]] = None
    
    def __post_init__(self):
        if self.chain_overrides is None:
            self.chain_overrides = {}
        if self.provider_configs is None:
            self.provider_configs = {}

class VoiceConfigManager:
    """Manages voice configuration loading and saving."""
    
    def __init__(self, config_file: Optional[Path] = None):
        self.config_file = config_file or Path("voice_config.json")
        self._config: Optional[VoiceConfig] = None
    
    def load_config(self) -> VoiceConfig:
        """Load configuration from file or return default."""
        if self._config is not None:
            return self._config
            
        if self.config_file.exists():
            try:
                with open(self.config_file, 'r') as f:
                    data = json.load(f)
                valid_fields = set(VoiceConfig.__dataclass_fields__.keys())
                filtered = {k: v for k, v in data.items() if k in valid_fields}
                self._config = VoiceConfig(**filtered)
            except (json.JSONDecodeError, TypeError) as e:
                print(f"Error loading config: {e}. Using default configuration.")
                self._config = VoiceConfig()
        else:
            self._config = VoiceConfig()

        return self._config
    
    def save_config(self, config: VoiceConfig) -> None:
        """Save configuration to file."""
        self._config = config
        with open(self.config_file, 'w') as f:
            # Convert dataclass to dict, handling special types
            config_dict = {
                'voice': config.voice,
                'accent': config.accent,
                'ollama_model': config.ollama_model,
                'enhancement_model': config.enhancement_model,
                'probing_model': config.probing_model,
                'synthesis_model': config.synthesis_model,
                'default_chain': config.default_chain,
                'use_smart_selection': config.use_smart_selection,
                'enable_compression': config.enable_compression,
                'enable_effects': config.enable_effects,
                'output_format': config.output_format,
                'keep_intermediate_files': config.keep_intermediate_files,
                'save_audio': config.save_audio,
                'chain_overrides': config.chain_overrides,
                'provider': config.provider,
                'enhancement_provider': config.enhancement_provider,
                'probing_provider': config.probing_provider,
                'synthesis_provider': config.synthesis_provider,
                'provider_configs': config.provider_configs,
                'custom_chain': config.custom_chain,
            }
            json.dump(config_dict, f, indent=2)
    
    def get_config(self) -> VoiceConfig:
        """Get current configuration."""
        return self.load_config()
    
    def update_config(self, **kwargs) -> VoiceConfig:
        """Update configuration with new values."""
        config = self.load_config()
        for key, value in kwargs.items():
            if hasattr(config, key):
                setattr(config, key, value)
            else:
                print(f"Warning: Unknown config parameter '{key}'")
        self.save_config(config)
        return config

# Global config manager instance
config_manager = VoiceConfigManager()

def get_voice_config() -> VoiceConfig:
    """Get the current voice configuration."""
    return config_manager.get_config()

def update_voice_config(**kwargs) -> VoiceConfig:
    """Update voice configuration with new values."""
    return config_manager.update_config(**kwargs)

def create_default_config() -> None:
    """Create a default configuration file."""
    config = VoiceConfig()
    config_manager.save_config(config)
    print(f"Created default configuration at {config_manager.config_file}")

def list_available_chains() -> Dict[str, str]:
    """Return available voice chains with descriptions."""
    return {
        "broadcast": "Professional radio/podcast sound with clarity and consistency",
        "cinematic": "Movie/dramatic effect with epic presence",
        "ai_assistant": "Clean, modern, friendly AI voice (default)",
        "vintage_radio": "Nostalgic/retro radio effect",
        "spatial": "3D/surround effect with immersive space",
        "wise_mentor": "Deeper, warmer tone for thoughtful responses",
        "energetic": "Brighter, more present for enthusiastic responses",
        "robot": "Original robot effect with pitch shifting and modulation",
        "parallel": "Original parallel processing with delay effects",
        "psychedelic": "Wild psychedelic effects with heavy modulation and distortion",
        "trippy_delay": "Multiple delay layers creating echoing dimensions",
        "cosmic_drift": "Slow, drifting cosmic effects with pitch modulation",
        "mind_melt": "Extreme processing that melts reality",
        "dimension_shift": "Sounds like traveling between dimensions",
        "alien_voice": "Extraterrestrial communication effects",
        "dream_state": "Dreamy, floating, ethereal effects",
        "kaleidoscope": "Shifting, colorful, kaleidoscopic audio effects"
    }

def print_config_info(config: Optional[VoiceConfig] = None) -> None:
    """Print current configuration information."""
    if config is None:
        config = get_voice_config()
    
    print("\n=== Current Voice Configuration ===")
    print(f"Voice: {config.voice}")
    print(f"Accent: {config.accent} ({'American' if config.accent == 'a' else 'British'})")
    print(f"Ollama Model: {config.ollama_model}")
    if config.enhancement_model:
        print(f"Enhancement Model: {config.enhancement_model}")
    if config.probing_model:
        print(f"Probing Model: {config.probing_model}")
    if config.synthesis_model:
        print(f"Synthesis Model: {config.synthesis_model}")
    print(f"Provider: {config.provider}")
    if config.enhancement_provider:
        print(f"Enhancement Provider: {config.enhancement_provider}")
    if config.probing_provider:
        print(f"Probing Provider: {config.probing_provider}")
    if config.synthesis_provider:
        print(f"Synthesis Provider: {config.synthesis_provider}")
    print(f"Save Audio: {'Yes' if config.save_audio else 'No'}")
    print(f"Default Chain: {config.default_chain}")
    print(f"Smart Selection: {'Enabled' if config.use_smart_selection else 'Disabled'}")
    print(f"Compression: {'Enabled' if config.enable_compression else 'Disabled'}")
    print(f"Effects: {'Enabled' if config.enable_effects else 'Disabled'}")
    print(f"Output Format: {config.output_format}")
    print(f"Keep Intermediate Files: {'Yes' if config.keep_intermediate_files else 'No'}")
    
    if config.chain_overrides:
        print("\nChain Overrides:")
        for chain, overrides in config.chain_overrides.items():
            print(f"  {chain}: {overrides}")
    
    print("\n=== Available Voice Chains ===")
    for chain, description in list_available_chains().items():
        marker = " (current)" if chain == config.default_chain else ""
        print(f"  {chain}: {description}{marker}")

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1:
        command = sys.argv[1]
        
        if command == "create":
            create_default_config()
        elif command == "info":
            print_config_info()
        elif command == "chains":
            print("Available voice chains:")
            for chain, desc in list_available_chains().items():
                print(f"  {chain}: {desc}")
        else:
            print("Usage:")
            print("  python voice_config.py create  - Create default config")
            print("  python voice_config.py info    - Show current config")
            print("  python voice_config.py chains  - List available chains")
    else:
        print_config_info()