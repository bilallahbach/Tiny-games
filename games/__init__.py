from .blocks import BlocksGame
from .bricks import BricksGame
from .connect4 import ConnectGame
from .eight import EightGame
from .game2048 import Game2048
from .golf import GolfGame
from .hangman import HangmanGame
from .hook import HookGame
from .hearts import HeartsGame
from .ludo import LudoGame
from .mines import MinesGame
from .pairs import PairsGame
from .penalty import PenaltyGame
from .petdoku import PetdokuGame
from .pool import PoolGame
from .ragdoll import RagdollGame
from .pointers import PointersGame
from .rift import RiftGame
from .snake import SnakeGame
from .slime import SlimeGame
from .soccer import SoccerGame
from .sudoku import SudokuGame
from .uno import UnoGame

GAMES = (
    RiftGame,
    PointersGame,
    HookGame,
    BlocksGame,
    SnakeGame,
    Game2048,
    PairsGame,
    HeartsGame,
    MinesGame,
    BricksGame,
    HangmanGame,
    SudokuGame,
    SoccerGame,
    GolfGame,
    PenaltyGame,
    PoolGame,
    EightGame,
    SlimeGame,
    RagdollGame,
    LudoGame,
    UnoGame,
    ConnectGame,
    PetdokuGame,
)
