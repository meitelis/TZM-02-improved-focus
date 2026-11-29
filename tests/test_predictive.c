#include <assert.h>
#include "predictive.h"

int main(void)
{
    struct coast_parameters p = {2, 200, 80};
    struct motion_sample s = {950, 1000, 1200, 1, 1, 1, 1};
    assert(predict_motion(s,p)==CONSIDER_COAST);
    s.target=1400;
    assert(predict_motion(s,p)==FACTORY_CONTROL);
    s.target=1000;
    assert(predict_motion(s,p)==TARGET_CROSSED);
    s.target=1200;
    s.same_target=0;
    assert(predict_motion(s,p)==FACTORY_CONTROL);
    s.same_target=1; s.valid=0;
    assert(predict_motion(s,p)==FACTORY_CONTROL);
    s.valid=1; s.active=0;
    assert(predict_motion(s,p)==FACTORY_CONTROL);
    s.active=1; s.direction=2; s.previous=1050; s.target=800;
    assert(predict_motion(s,p)==CONSIDER_COAST);
    s.previous=950;
    assert(predict_motion(s,p)==FACTORY_CONTROL);
    s.previous=2000;
    assert(predict_motion(s,p)==FACTORY_CONTROL);
    s.previous=1050; p.decel_per_sample=0;
    assert(predict_motion(s,p)==FACTORY_CONTROL);
    /* Exhaustive symmetry and bounded lead; never assert arrival before crossing. */
    p=(struct coast_parameters){3,150,80};
    for (int v=1;v<=100;v++) {
        for (int remaining=1;remaining<=300;remaining++) {
            struct motion_sample a={3200-v,3200,3200+remaining,1,1,1,1};
            struct motion_sample b={3200+v,3200,3200-remaining,2,1,1,1};
            enum motion_advice x=predict_motion(a,p);
            assert(x==predict_motion(b,p));
            assert(x!=TARGET_CROSSED);
            if (remaining>150 || v>80) assert(x==FACTORY_CONTROL);
        }
    }
    return 0;
}
