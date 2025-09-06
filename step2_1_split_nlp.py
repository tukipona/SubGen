from common.spacy_utils import (
    init_nlp,
    split_by_mark,
    split_by_comma_main,
    split_sentences_main,
    split_long_by_root_main,
)
from common.utils.models import _SPLIT_BY_NLP
from common.utils import check_file_exists


@check_file_exists(_SPLIT_BY_NLP)
def split_by_spacy():
    nlp = init_nlp()
    split_by_mark(nlp)
    split_by_comma_main(nlp)
    split_sentences_main(nlp)
    split_long_by_root_main(nlp)
    return


if __name__ == "__main__":
    split_by_spacy()
