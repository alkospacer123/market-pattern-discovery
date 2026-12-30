"""PG10.2 F4: reproducible all-three/CC package and paired rollback contract."""
import base64
from hashlib import sha1, sha256
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib


ROOT = Path(__file__).resolve().parents[3]
RELEASE = ROOT / "V20_TradingSystem_M15" / "V20-08"
MANIFEST_PATH = RELEASE / "pg10-2-release-manifest.json"
HISTORICAL_CC_BLOBS = {
    # BASE+12 ControlCenter/v20_admin_control.py
    "7d324a3fdec616e6050aed3a7d3b5c24ee9f9c8f": (
        b'c-p-?TX)(>((n8VjrK*F0Ks<R$#|CUI|N9~4goLVc(RU<j*uFou~4&W$qqZ4|Grgy(OrNu+4VyrwYsaTs_WWS=(^tTw>m#*w!86y'
        b'77hHJ_VKi%y}us8kiCsa_>0CO>O5$4OF}!Mp%#+J_5!9wq3wFXy=KSJnucDqYd0FhFI(Spya>QJYsyHVF__|$mhCt+4kB$7M8wxz'
        b'vi0e1LxQNSE!ISvM<KB{z87iRkUE4hZ4<MoVf!%b?zAP*>_8(vd9)+qHZ`9*whvn@0i-KX_gKWS`$Y?=cH;#uePWvD!VZ8~v+-^;'
        b'>3z^5`apsvCy>!NbchDzENu3mc}yd&2f(%EPK(y?x}k3DleRV?k0eAIX)BC_c0<?o#ww&6&9YW;6o<sJG;gz|VFWk^G_oU)2CUJL'
        b'V-9;1(_KJ4@-{?GR_{#>|8<EU+2ZkEG$3Nh+GcCtTdEaoZJ#KxzcU)BXUfF%tsP~jU%{)I5)$>qhy&-xlGk`CIo@c@rf;W<xz^PT'
        b'{qeNZg6({tKIu)3ztZKSdW6FV&gy2P*I$gL6S0Ivb{OG|tsOIh4<I&M{68egw~#m#*a=IgSHoFvF`dC$MAQiN{>A4$4Wf|xS|5&$'
        b'gr6O!^HWQSop|Gz$dUGzon#<cZ^zTO08T$YJwJQ>^XV&MuN-oIes*%UI_aEth_gC5ef`EcJ#)^;t5>U6dSf;m4}0_BJ{;hf?9bcK'
        b'L&-}~2tgKYM%s7`fWrIUVtCX0WL-_iqyDGofxCyNCwtf0Qc#?of_ORn4Zwt??a<BE^9caEwOgxB>*u>a&Q8C6{s+vNj|Rm#^VTg+'
        b'd13tjg?ut!@VSk@pq??JkuSCrX+q~6>Jp~eA&hRk2!)^P|B|d|h#I$(nvePdt3a;X07oc<Z!bZQK`Z0nA)rqIsJrL8+RFC)7#9Ov'
        b'joB*#3QbnNcfUp<T*b`x+rakz^y6@5UCoB?#-sO_3#&gJ47nIJH2BkzF_x5-oyDHK$XQ#UTNa2Ups6=2ry;JEvnKE_Seg(FNZr(s'
        b'{4@4IEG0aPh87|YPtMNqN%bQ8o>-FD>IukBYvVDrc-1p-J2CA5f*cK?$gV?%gdre(3@Buqq!(v^C^THMg0l}+Ubx}b$_VL_MooFf'
        b'<^>1itu#Ii_B7JGK$F%145pZ-#-$Aqi|{YBJ&?1HwjYxrVrhVf0ffXnYc%=T8;=Gcl6)=!3mOQNHC=n5V84JDeB~HOj4i1)){6Qr'
        b'35~$s5Q*y+WEgx)SCb0e76Xb7#8iy5J!ZLHXqZSxI>dJ1dx8hUJV?dWZ1fS7-MXIiKK4fA-rMm|k|MAI93(O?HAFD;sl9o?t;rW~'
        b'RTh2dF2b0YSrp~8EQ;yS^HF>^9S=asDj6=|D#oICfQ`0R+=$2*&rJm(+HG?m&|M<N;Byg6d<28lUd6r-66LJRK=$A}8~*)zIA2(!'
        b'K{c+$bLYa+k~=Wn1Wsr6L($<z)Yr`-ePFnPC^NUIZNbHY2mbNLl}CJ+CE^sV;UH`IBCw-RFvs<r$Y5Y}Hg*>fYlCw@bG)$wxAi-O'
        b'7y;P3#}jaU>GEy{frK~mFOHn93Jls{X$%z*wBd^hazMc}1B(q);@&M%z#*cSL2HV9XuI)d%Rt4Snh^Aak@Y}!j0+#U6A)H(rL1e{'
        b'O?1!~x@jT{KZ6r$lK>5jq1(*yJUx+Bp9BW(U~2!TopxTmIr@bEHocxrdSh$&aX496^U*&N-SO>v1_)Euo?17v>16y#`?q-O&xXB)'
        b'dg)zV4JQM5yN3`oib8`jz<FxDh3Ibf3GnYoc&-2jkwReLX*R_cFoB+T<fJIvrI-U*F#idnSYoU|Fa&)+bW>t4a%UwdozC}>Ilr9F'
        b'7C_Euq3Fav*k;9cfdkt}WW4}`*^BH9$A{RN&!`e%R@SehL^d&n(Ynpe5X+epp>DT#YA&CbH9f*;!XP*%5JC9QV&1<9h{5^m*JtO?'
        b'mV>;y3(|lHi2->1wb+gyqaMQfa)|`@+Ep@%fd=ErL%RD4a}@gtom25ss<>P=d}_PEO#8{q%>ddBVe;rxV(U=Ti|Q(lD@2fO5J?Dv'
        b'xh2rK<m@pA2jQeACt#)TbxRe#Vm-GCsLH9KE(q{5jtRrHS<yJFKXGbpdkbgea)xEig!sx0#j9tF$6`9Q#=Y75Vcs7In5km$NL&fN'
        b'kvc7;Tg3yl(mugtOD<58iz2VaOHvP6#W7Uz)s_r;KNX!^Q5w~5nE6@}`4Sl=p;zokd|tOkauU}q<rrlc(r7?4OZR`-yYDAo90MRI'
        b'4>S|b+fkex8D!mqIJB2O(VP&{VvJxQIc>#TNced|5|S;k!F~Y75Ifr;gESuVd+#3Yt0uLujp;i#m>{lrd6AeKDM-SI7Gx?rLGoKB'
        b'fR#K~pd=rW*9ER8!Q!FdrlAZPH}GiDz=adnkb&X7PnU-NqY8L(@|}?mZbdO1y}f9i-({WNk%#*Xt)28f3@dC!V%_(+vLa$~4W=By'
        b'4u$wu8n!#F+vWEP)PIDmMp%5xExxokdDJ1<iM${tsf)l1qcuU^+~UF#0FnL_HdL$hl!Y#FJcb!dH-UNEI=K^ap*{+!NcPN&0{)2%'
        b'x|>1+JpRy!zYY7>i{Sv{vfdctpus2WvNx6^kUL+`hl4bU*1s0{C&2O>yHs?u&LqzzsS?VT=K|#fGk~U#CX3;0c727In2Ej5Y?2jx'
        b'8*k`*KO3U|(9KTfyw7Z9A@vfM%sK86AO)%<Kz~wf$_!CEasC$!8!EzRmSYKzwgixp=lLTQj|+q*q4WXjOde$^QvvFw{wx06cJ3O7'
        b'fhMT&E4aj1UF3F<Ou7(TeN_(D4xP34NR&}5+lPaOGj9=5D2mJ|OuNk@d6$oWzQN%PtPi94hu)%pDeaL9puj0aLT~F#Fh`}ehQNV_'
        b'yV^7}O^Y&6lXwHwB|HACL|##HIhrq~K*;bnc$mu#AxQ`cnsgN~G_xC-i8tl4p4<lIbQ=A>oBG$DIA~A>yf(+Xal8z)R}nZWBCqv9'
        b'Ra}Cyhc_IVf&ds;$MZcwWP?Lo;3c|n&929`=v#>N$-b-ZdC*xypcBED-t5Cmyo!Ih4C#ZoaaUCZiC|W%_?^GSs{<8LT~Q5$rR)tp'
        b'j3!ocT|AjCEN)b#wuyj)`}RTzqBa)qw<&O8Pzt(x02^h=XT$k){Bf^Ne$8)uC^a~e4GFps)DLF|w?C-fM|<{dh}R9==>{0r8pnHH'
        b'wNy8o+<+uUlE9Rfg}WOW&~jwcxEH_Fhix@}F@v*Qn~R#&=UkTf+;bQWhLgo;q2w@k8H>T2+(RObUy%*@VKF;3M&EdK`z`o_Z6Hp>'
        b'StRaprO`<*aFgrY;_YretCdXU@qq$*ByRob<lSfnHXi6XDAD^|nwU_3VVFh_O+i~XcU)cZU$ZJp=PP4AOHYi@qBsB5n%|7TIa$5y'
        b'!DwOiCIjp3Z2IeP#yLLekH$dYWD0MK*{6KkRCf2p>HByg9Xtshy^sc2jLl@v;9t<Y@QaKf(ouL|NX`{9*Pnj4g7|cX5kGFEo9!4P'
        b'CA_-ERoAo8b?d5MwukR*U#e053QiVGQ3hBsk`trtC-6VM--a;S_s>q-BX-S5*b92-4UA&GQrs;APVpZdGQTS0o;o{P;ihYWE<yB@'
        b'wLEWM?!cuPrFitD)9Gk`<u@Zs6CTb^e>#729M)L;HJ17k5<adwkenL=PU)T&zAp989h|i^+iUX0_3pX3#$(A<OOM$4FWP`|+`~A~'
        b'q9@98DJ*C@YdZ)amC=~DiT%h92#uL9y)`$Tyr7xC+{hP7EAKesXw`b7V(1K7vOX%T-F6#NR6=fdQ-sMEhioIwkoU69Oib0(dQlX5'
        b'%Q#Z+3y>)J_$%4*C$mOYg{D-*91xYv;GOqPG<or}#jkGB(_nK1b~4Zvk9xcS%XvP05=GTCzEPo#s(0iRG6};Sh_o!`xkeIpGhjPr'
        b'1W5_M4QFKB>Q8HGZ#;-Wc@_R;3@XAORuunp7_Z~M4A%NxrJYK%W_!!~8)zJD<4Bea@U+yUw}CT{x+k3jaIhrX<($kU1c-fGkc`rc'
        b've`MNhzO!vF204>?a|eIh`J3RkP8+VBDo8TT)?x<Acl>6JQTw;bJvu(oNLDkngKNexfLHg#liV#ki8@kpKnj@%!-_5AMW$IGFJ*x'
        b'9XTUW5^_Nz5A@(Yjxy0DYsq^+#Jl<m<}&?myN~wP11?EhdgBFy@fehekDr}_RDh^hzKxC#@y=8zAs`1`FRvBj``0=!%CzzIXkf_I'
        b'^C*lR6s?TDS)zVrVcE*i$Moq+w2UYc+JhU2S0U~(^h@u4UHm$pPTrfv{kSjfEf%xUTkuo!XKWvP=-?3s-!U;Atc+21(*?Ng2`|8c'
        b'7k>Yo9j_n<1wV98`q(8^O?NVfN!$wbX+LTwX7;?=?@82;Lo7#MNef|z_d-IFd(Yab*tP>xVP=BMC2TkzW|#HR+Fe3u?UNkr!jikX'
        b'H5Hq@oleKu>0@m6dKZ$K4aQd=r=!7L^@<AcVtz&=+I<>8x);GAfdiU*?t;QUH+8%9Z{~|xQz^pLlwXD!1@PwG5gY8IU9Ox$t}V}F'
        b'fxT<{cwCg3dK|_4JdUNEj=*kA=|j9t#FAUQLwq~PNv?EvhqpNbzn=Sh%py)ssyj!r5Mh;YE9$p-kmnUE>P|%{`rTmyj-Y%_q6tLr'
        b'?wmL=#u%euMUOriNlERy5b<vqxI2tu1#NtLkuD%3%JxXc*^HMu3R}u=SV86)YF+N3Zk6`vtD(<ZC#~15v(wh=SFiNsAeXz4tPI%Q'
        b'tSp$M9#aGZ@*U#XjJq^Uvj&%<UK(}w8e2j-Upk%BHwDZ%*S-^O2_MnDC!>DMS<hX39UYZQY+&F7!RVaK2wt<2<a?35xW#v(fdp7a'
        b'<U|zR^$EDyI>%~o9FWJSW(L|eB#$2D_l6~K#T<sXCArSbk%+TA;+;B%R@w$bb~tk}FR)P3omwEQV$+qOC@>52>&6u=-%s3Y=HQ*&'
        b'$yuj!Oy>>WkPlPdSEL9fozEpv`;3x-xi$~Io7xEq0Q|#H6omAq|CYK)B=~%4v!7pLiJ7fb=DUNwgCt~5wv)sESS0rzY6)Y!P2zSV'
        b'5561?N>i1)_VB7#B_SR+yoF|vd_QY5SLI6b=;}t1iZ;>mr|;1&8i@A6+Frj*bI2dbE~>xiB55vC7uvkXFufPK;08KP%jLE4g}Pi;'
        b'_r(_pk810JDU5`5Vwre`l^$a;aV@|aJ^&%PHpO%~`Lg9b*J7T540w_L_Q7CSL~>d8=Z<NXA$<KG_ccDNwdWf;8Hd01$It9zOzM0G'
        b'S{ZrY9CjJHd>M8#>Q772Do5ieuTFR`BDx+q<)v>cKW1yAFs?cn`2;XG0nHlpihBz*pb~vKQQp+Og*ik12tt@*rc^EtxSq+L`h3%L'
        b'axPN&S-jkMQBm~^HO^^3ROdUtqvKNki)L?@-hGT-97uBL214Wz^vnx1S2i8lPDmM!@}IJ_Gu24hU<JDt8>cF2Fh`a%<OPw%7wKPf'
        b'TgfK<!d`!-u%mVps|wo*1{QWp$}|UmMew}J&DZ~Oi8rSwX$M$!!FTUv@==$^M|5MTo(p|&Jwxwc%@@L7EN0hp?5{~!BGJuNpMN-_'
        b'`YhL#TL$GX!P?yET5IyfI62RCt{l_!x4&Sh8vFHJDcKSw|9m=@^a$jKr9Pq;%<b{6$Ln0zlV2y(o5Ll)+`;cF?<IxiedWDegd#N$'
        b'k3#(NEpK3tiAl1T`(`0NEpjZEcpWZQ=9V8xlpS&xcB^mc6A5{(O%)Sb0fh(yZ9ad4QHNJFMR5klmb<OZm|m_3=q<Snoq^I&6QOLt'
        b'8RJp`ja04`@k=v_Us^JNNg1lEu1S7%o3i2VsB=%n??@))<TZCFb%mK6RmkHem})Gn2y0p{ipzK<&yGy}rMf<&iZX8?w9iyt@=&-y'
        b'06jdE=&C3rMHo23!<8Xcl5a+n!SselB`K7g4wS1o-BQW})6_51aB>$6uD9|aZp<_Wfa|I+*_4x$I^&RSoZM>`k}ClpTmDtYMWV@-'
        b'RV{2I$q^!dq^y2R7*GpKqxVGLPtG&wDK~!}qzdVg;7a{U1=}e)G*jBuZ*&_~lvmg73bX*VkP!kIO0dK#{*z$*BANwwE2&<T5kM3R'
        b'rGW#P9iQB+`SAia4sir9xT^j^=|$xM;)R1;Cw91~tzOn0NV)fRe+5*TG29o{<A2ABX7+Chg7$DYHp$qXdGc5cQI2%1ys<Ggb-Z=?'
        b'Sn|J<OHR73pWShjZP4ykXhXq<<y|dGdzA+LP}ZP=$3N6w^d|z#?-UNnuuVd1{0Eu!Y_0'
    ),
    # BASE+12 ControlCenter/controller/cc07-v20-operator.ps1
    "62635924eafce66313f1020ecf1258c23c3e44f4": (
        b'c-rk-ZFk!?vi`1LfwR?FiYFqMvLs7#j_$4MD6LN%+m)R3#qs5VNYG+Kky?_nqjmh>@5}(8NLhC5rrUn$hr}WQ41mGBJTn-6!wwHE'
        b'r^mwB7fS*E#X0*49+I1kB}<X=JV_7O$@u+v!otNeNpqH@EaI!!o3kKI7HpcQf-j;lw`<?P1HTeJ%aT><36{js+GZySTc(M>^71f='
        b'VWKSOQN;1#U!%!eb`$3FWR<f_EICXk823D}%z5kyyLNH7@FS6b2P+EWtA=@5!%mAvja|IwQRqYesmL3~G8NaMxG|cB_$0hlE)4VX'
        b'BFj@4bXi{{z8G%0Y>&O(bF6F*Yf5lDJ|(kj^$S)T`W0enGE4Gdb<j3N*kPIjg(Y8Q0{&)svV=dW&<&~Zl53Hc>2hMvP>%tU#f;+L'
        b'D;OF2L&K<<wfZ<slXOJg&r%VHQ~;}n#uO*1!Tc7SNa*EnVb{!hFVYOzehh2N@>*S=>Co^FKENg-KKlTi$y4qN%jtiJ!fX1A`*Zph'
        b'J?b&`GHV&Nx;%XGED~~zBEVOEnA2!4iSsmxm<M7f(htBuuHRYI3woy_5<C+R_FtyqHEiyK=Q%wK=Trmi-?Ah&Y5`14f)@+nH!fyL'
        b'5?$7lkIjO;9`MP$4TFXiCpm*A^ERKS$ql2HySojAWf(V#VN0IRH$*@b%-b5x!5YYE3)>lN9@fbtdZ^1+_<z1$3I?kTOlIJ^-ONkF'
        b'W$rG*ECYImrbJ7UYi=~I;Anx|Vkgxg0fjSdp2LD>ApaS&W<2)UMVQz@2vZdemj?$asv78962`f?wFK1$OQ_FzHXk<r$*w@RL9G}*'
        b'gKqpLyqsB<oY}O2?xJDp6@zqSx%d?39*Lj$H*=VU3n6OE^56||t2!$-;_eqb_vS{e%5*D<K?sB0yuY|4?q`3q|55fgh)KYIR3Q##'
        b'P0}}?d=7cK0?K~%5T3?#J%=LU;=8|;*XpGUlxCq1J`dT=y=aK@!rvX!77T`F8@eSou}Fa#;B3+`U)x}XVlQ0s$kwky^rc}CiuBU7'
        b'uX(hB^9W=1ZNr#aEvsv_`rruU&-R|x?R1P{eMH<{#fo9Lx|`tz>|nohxtS9EWR@wDNITEg(0!4HSMwbAegoZL(iu4H=MVP5ivIr5'
        b'-kir*04P#A<|NL3FQJ@&6vU2f9xiJPPE2rbj>jMXN-%vKl1{pU@r^pLO*G~IPdy+MWClI}=~fp-wgMH&7?HDA>ZEo;{kNB`<gtEZ'
        b'D$|FZ<ZSu6@Yq@=K<>XJ7Rn(>;V8tyrSnaVyBfQzSj;p*V<|lyA(T<N5dIH5f<eQ2z@rQpQ)))!uoV6j!HH@&88GA<b^<W%S`>ir'
        b'EV&WsbS|O@Cs`z@d)_>Z0Py9$NK=+4EXOmCVO)I01R|A;5FS$730xS?ZnHza%vY%Za>Dy)A#h{>3YUNjR{%;=b_k~t#=tLNDAEG-'
        b'6b5US&jk~o06Q@>dW@_dvOHM98Uc2B9~q!NA18Xr;)Ko8g!^(`Y{9dSuu2=Wi?Cs`%7(kaRSm4)8YSc*?4?&{U>`WDZ1^o0?j^D-'
        b'Lw1q<hLZ-ap|If3I7A48sP7u(i%=_2T_#cJt=Vk7<QWJO^)5ggvk=Nk9x;oMD3gGc?fuU`TPDs<jmV5)#TS5#1aK@-w7z{{69p4M'
        b'p6XE;3)}>4hJDt0r`^wO;RW0~n6;h*E3r2XgYGu~4@J?r?!v;+p|FPWe}K?jr|))M<Aq%M3&W-1hDoF{kQQ(L6~q()MGnG|ub>5^'
        b'T`(6(>}Q&wxAvm1At}deVi=ixB`ueTD1u;kz*as^5+Rsza_XK=UX3R%{5Tw)9FC9i*XyH`(OY+Pc7zYpACHgD$L{Ib_yix%N7Fa%'
        b'+jr-q^P^LGF&RVnHvDBgHSRX}LoUGf5-?L_Hd_V4Ky3uq%YD>tS9UDHfN$7je0WN6W(L~41U&$aM(CH#LBI<gkbzPYCIlP6IQtD^'
        b'O%QAb(UpK06zH6TQINX-e$QbTW0s;@Ff1Y_2$7NX@K-6HMToAVoJ<Fph>t+{3StVNMm}NNNET+D?5$*|4(U`IigcL^^cwV&ZQ?rY'
        b'a^YO+Gd6~e2{32<d9sSZI9!=^gS?VrtQ6~eBsb(_hYG<TM#tylS3sx0J+#KP(h(P2k2@!~U~DET3`ltvEl<{O0Hm1l8A$3`-fO}9'
        b'VGPs#;GT^p=SQRC9g~s(5cvwWDJDi~eq@8xUS*iv;OEz)qhoW&HZgJzK`zuL-6VAb4i?pynp2t^6#bEzp|vuv^}iR6HMqQOHG6kE'
        b'rbVl<ia*AHTgux5HQl8b#W3tp(gzg1NA_NvEy@VG>Lgu&7ThE$N-y=#*bHbd1e1MHXHUjIx#N@b$<cVqc#x9<%|keuH1v2RDItr{'
        b'6@#u7N_RGTHyzuIAkaoR_0pRR;I>l8Fb0Pr38Ai|)MPSIgn1vqlyn15h{QsGU&VPi^TU7~Q7#pcn1xg%^D4nQu>p0CQa6to#hv>$'
        b'%zK>2DJA<Wa#=Znd)lftqE7%kmvR&c4Izfvk{;8}fNOcf08@QowJuE>q?KC^W!4p7fvz$k#Y^DYz_~9jv`=CxEf(B1yAy!jlt7%J'
        b'K}-Q$EW%I1w>+L{t0>{m2L5KOA?z!g#KfHl#C5Mi#J@544B?x$B#34e4XPx9W;M&h2n}zr%0SpwG0d1m*RUgPR0~)`EPnhzpX%vI'
        b'=|Sb+;s5BbO!s1B{mQNXfKIxXx9w)%L9M*UFxvKxV@AfM0?;QIHsykTai!=O2(4l3GDkW+KRv^=!8L4_Gcwlf9K@nXVFti}xzatG'
        b'og#>xo`X3AsJX6@LeNs=(0|D(n&fn7Bkc9@=p4PDPKCmFWy1U~xT2lz<`GvzEBNCbOeR<Mr}`H?r*tehB`_}!dGvLz<!m&aeg^3C'
        b'>geSA&%6ChF*6D0E|>PZ+{%lGX4vv8&+!ir_@HezXl1Mt*)pK_m-m4EBy05eDiwpju*~iG5Xu3;T_(G(+78K7Z12pprxhbynzJ+x'
        b'jFF7Ual^m3qr*3_{qd_Qz~kd%cXaZ~MN0r-`lfyK)9C2j{cdvl1|T(d!yq0yl?JQEv&re{YiNDj>bm2fVbD)U=O^Ro)K#niSPevx'
        b'I5wW0PVoS$<iScn`|HW+uYk;{8_x1(JU*j^x$jQSkB)UWdZQ42nF;~;^U3IB`t}I>sV+!qGXC-1(PUieDT$n(ygr(|CHxNqCQi@6'
        b'-JFjP&)YEO?09sDvO=3Z8UI|&boj&g@C^(o`u_M1e!wch&>p=$f-$u8)8m4#TRp!YpS!4f_j;O77mO#!B2KZvQ*ThsAcW6y48p<7'
        b'g<$AWAJCWsu+qjHgom;fvo+&Oi0{$;k<o8TIvQma*IUv_kioae;8VT^+yz7<DZ@n|Qo_^<`~kWVcw4gn&(`86V<Z=C?D5h2G0B@0'
        b'^T`o}d&&#m<1;ctYW;mCKcdJEvjBKJ-weGy9slee9-mG@0+ejPueYZsN9U)L`VKMRS@uOoKYCU5@@mP?_M`<2)LCxmL2f9OEk%a='
        b'Ydq}dA>gfwr<ERd;|_k8$7yJnQ}SxNe9iN*Ew&toi!dJ|Z26-P{I&%ckA!XDY>w`WD7siwb*~yjKLi%4y;m{i9z&Uzm*+qVTXHwW'
        b'L2h$KqPWr^l|9gkhRXAeM2?u8z#L(W_!$#-DvVS3TP6X~7AcXYoL|fS<AGL@x_BmBD$7)X%^-H9phAb_C9L+><C!Nd^AATg%1-=^'
        b'YW_wwRaEn3!T75kZn44#9d5D0l2xN*62Kl2M0j7O3VtxA226!1Ao6ugT1g77Ax36N<SPqE)TEVWCzNzb1yv^Ha|oXEl*d^pjiy9W'
        b'j02Wh(WPFniX=KiJE^r}_~+V6ZON2_+Icor5>GW_(umScdgI>BpPEkX*{qtT%J!Y-MaLyO&v80sMrEc|i$P7hsj~Ac-&$rO&m&RJ'
        b'x20DiH|ZMky96%*eTJaz^yK&#mdr4<MKxp!U?;K8Zpp0tMlvwP2m;kaLMTS5FVZISu)a){p*5MR%xWsp1f8M0&SI5Q2b(UQfu(sa'
        b'7R!9-ywpDdR^+U;S3JLXL3~x$g{*#+<U_*uC1%4rRR^Q?sF;VbhSUi6CQU%AB&Wy$Xy(CKWT=PdAZH*DUw3Ws36%&Jy8t-{praC)'
        b'by*2g+%i9OPR*yfKz$v3rza>_fzsQmURIa(w2I{s`v#39hFe)A#FAMWq;(5v`67|B>;!O*cwzltxO&yaZtCh)UtjIMef?q$4&A2i'
        b'FefTT>)=+&bY(-wc=8~*6PF|#2Wo+mH(4%nN9M&aI*luwqawRfP0yTTZNR4TFk3~WgY_u68sZXUjgKthqa|3ncmvDr5Fmj_JX8z>'
        b'L_j>Gf1sy3d1k{4TD$NszrD?X+Y3H~9oRtKritw9mhp0xd&3JXvCPATNP++a;qu@B-a?FG=ZRc%!$=JCrK*^8Lw~rbo_r}QH|2@F'
        b'ROOcH4i6ub)Xi`J{P&XhFqG_gDY-CI+`uJc-Qn;8&N#PMdC(UzoHR1*;2;(^4OKybWht{Yu%ban_!;;F1}V=I3poWAAX$J5%rf)E'
        b'g@~_1(D()TK1l=p4qb**ZS7E3Hpxdl4e+n2TTnRRJzt`EFW$;R7F`Kcyw2u4#onL^I13spHIq#p8??cu)1<$4B;u=lZobrgf@qb^'
        b'WtEM&DJoEnewcv_i-vi3Ps}WN(X=K_4Zxj?bcaas)SH7eKQ2gev@*3yoa8%rQ`87i1sPdAtm~pel^sQ8a-7ol&nyEVp|8tN_(D`2'
        b'C62f8b#Y-q_Z3<RtPlQe|Lz?A-@p4{)1O~=zSH-It-U+zf?EMS?suRAsZq(JB3E3+6gP~ovCf!WLa|L0meMv8iW#>yN$Y;SiXypo'
        b'EwK#6*QDxKB4ggtpS!!l4%fX^iq~>qul$M-vGZALR|B84>Wb8<LSU4)LQ2#-v^&Fxr_>{@l;3R43nHR4880<SmkYz6+R}QdpkA3U'
        b'U5^Y#OkuFpE>eXG2&7mErrM-Skqzp%9#twhD5?+isKVyyq1y13hf5=;%Wy+qi&>nwB+dxt)p{|z5u<H>z~(}8m}M*B@9070l^eH`'
        b'+Onq$Bhjn@w7_fmrwmkG)kv*{L`|l2(E4-VR|ulfc68C58cEq8?6v(G2TMXYei6o4G1};s?hT0zt{gysLro9n`XI^FA*<Rr_vBok'
        b'E;gfa2YP8NO$By*H#vG|ogEgMEiv949G6jBVku*B*>3dPp10@tLA%Xo+z*`opgWs&_GZDL>-2rm=d(`NbNX;ZI!|4|lvxDW_<+f8'
        b'9bmPx5EEjnAV7;o*ac>bp$Sd*!o~7@d%0%+QqKh(!k1VMEHeDC<5j{itdOA^<LNAfI16k!UI?o>ni@KV5X<4B2xegvh7-bhHW648'
        b'rlyNzySAzAE&;7?8#QJO9I@BxwPt>2uj{nBv;A2w@Owem?~6fCwA(GwpY3<N8Ga~Xi2c5pac9=u+v85ZGiY}^1K#!gf$;Yof3Mf-'
        b'_r0Fuc+}Yuytlt6dhJ<nU+e?<Zl^yGd$U=$v)A|b_u7LV-xu93b?%5>XVCZez*q&&pzZjM5UtrP*l%~*{eHXG?gnix0=0~mFFKt2'
        b'JwE7rzSr;c_WNF|-)gnmEw9aer#J9>{=lKm?Z9dEcu(xZbOSz^wFXXaCWO=L_B<haJ-^-dJNx@Sb#4XS_Mo%pv^k&cdp&Qj9rS$e'
        b'4Z6P9622G=yne40>~-n$5Ck#1%3g1zpz1nQP&TlC%C<I4dj%1dEJ>}&az3<<XwLi<z-@fPEc~A&TH7UjK^D{a0Mbtv?8+=*Dqa$r'
        b'!g{s~DN4)2dC?+iZ#o5k`NA^H+s6mUyu!``>=>(oF`iaH>2X3PmeBJ!1CT79S<hV<gpEm68!igDl}e-0EtS>RWxkjKLm0l$aYFI&'
        b'(pG^PHp%aTOsYVaZ)H4p?~@|4ChM3tLyM+cz1~vhdAs7_UfBd)WvD6y2;GqQX2JTSDvA-*1BT9&^{-A-x^FRW4Gg5#hR&rvzM@;b'
        b'12q7i)z!)!WpU)RQ(5;}q9z$snYnqNI*?aCC2=_#DH9mBR2j00oYiDQGIZ)&u;N~g>5sTxDE`AMS=;)e%p7>Di&S4!R}U_(GHKzQ'
        b'rEP{E5V_+Yx@6MniQ!sghEA|-+*Anw6j=2_mdRYIzt-ig)9jRs*c8HaH*f;PRojfm>`L*X(7NZEAX6_~w*zVjV?dYUF=De-80E4X'
        b'20-Y@A<Q7HD_l9f-3W25K!b#2!Mn+{Pbe!w$ww;v$>%)BToL*{tat(khQvWRIn%K^mBq0HuWx~r9GEecZoYr>ON+7an+9Lq81qP1'
        b'v%Wh5r-=v8Bk+rMMUw$2Ya?*0u*qGmuCp{l+9@kbUP&(Tr<Mk=%IhTzKn=7Iet>AxM-Eg+AFU6tw<cSh35`)ku4vTPCP^HG>4Id@'
        b'mDOM<H6Whi6NJfgSqFG!(~C-w+%&!iyuzaohcb>hr0@FN!$Y772*Ch%Ca=HMX9+c#SfhwlHxO0(hKD(@tl^k4ImSx!a{L?v8hz?o'
        b'B+4!;nX00bOT7$zt*GWHwz^nAKTs3Qrd(nCZv3Iyk#a-}FN)i|hdznIK`KHgNZV-*I&G&@4IlAq2zkl9Bk-!k<}%u?Lr6TNE}!qm'
        b'I@=X|(6<_V#G({@=!N(ztQiF@s8|+?Fssh+cltc`Uv+xy3ySy>b8OH}9sEpO@z@~msPdNRE{x(clI^uhYWl+Zfoow+JU{~nung$)'
        b'h}@{o(1Kr(P@M7uI~<A1WIZ}ec@bGHL7sk!Y4u@w&GHl~UpJ#0r5}Y$-+dVB?3AmOeeV90uVyxTdEnET2eY@;FBl3;x4Gch-mc_`'
        b'DkQ>cO>`~jLNHqT2e$s>0K%;lY%iX06Wva%+=Kf3fKuABGKi8r@F=t9$?|JaIo=x3rO6)w@i(b4B55n>MIBL<G1bBtDj6=7#+0rw'
        b'H@<AQery9ZgRTkXZGzg6yd2n2Dy}GY5GyZxOWpLn1NJ0SP*i-}ZByJfNcT<Cu8HKzOSfkCXTg8>G`?ZzK5pUZ%?FUGQudt#HWx_u'
        b'jf$%Jae*3sJU})PAXg+@@O&#w_TsUT>!f^}&HzgzDZQn6tK71(kMw{!VW!>}X<~q@{|{p>Ln#'
    ),
    "ef2fa2cd6b0ddfefc920548995274f123c5884bf": (
        b'c-oa&U3c5K5q;OMK$#cvL}Fz-n-'
        b'8aMk0LXP&N`AS%gJVw93F}UEv_koB|zKSZT@@j0Hi3&vaRaDA;H05FqpY>2eB+`IPCRbu^?I|Sx;o?ihVxpvk#Xe3<bI3#akwo2('
        b'OvQc@Zd4u!5@~$s|)n5GC0a3re*RMWR-'
        b'2r{mq_X%Z$1YQlw(JYy0fDenbgD9TK+QKopxBA%yWwd9#{*=)htg(`TkOcTZOLWEpOwk)OU1Sy826`OMwWQ?c$CQv-'
        b';vQ&gYiY4Yy85z?PskC)(Sti(*B#XqYWJ!b-'
        b'U|6^Fel#9@VoF@|tgAODMOlQLVLP)xUb93p9wkuD<}0QacwLI9Ou5U({Dv2_N6{<F%<Wi~)rkwSWWFDlsw}wgvt*fzLczvNs6Ztm'
        b'lbudA7RnnV9>H{#EO{+lzjqn^jd-'
        b'd8^Z2L8xS6sD<RVSx^$fWP4r;Z3NRidgLK^WrP@CfCc&$YWUO!15;{4?LwVYQT?{ub<cazx#J7KnUbJ*`;xil5GR+s5lF~6xFarp'
        b'48<#Yza*=RC0Q=|$CMG|>XN=^?5o1FeF`1)JHLjiYU>g3#;4rY@n=8~ayVGWPJ4@IU5k+LC<jThg;u>Y!8hn;!TmQ*8dE)O;|`R~'
        b'pq@1V{)=tunM@RvF7A07Sj>gXsqeDOMbad7zN#Zi3pCVKJ9JbH5!zC5%#Q}4_hTzHS!fMW{2=S4!1*O*Ws76Zv$ItG~VVKDQ)48H'
        b'p3le5wA>;I?j3QxDes+S8S&Z^e<(fbW*3hsttnI|cSvTs2z?)TpO`0MEK=l9<sb1^#ImbvJCBa!F!zmBUX=ed^cJfl35obkILRLt'
        b'ajC?YOdP+)YKC<=a^|8pLTf--JZWj^H#W+AR!=rIYA26N;wva-ysGjW?C-'
        b'IFw8agd}XO@>}3gP0?sd7LI!3kt%xltJpk?Ze4uZ|a{<z4vFM4<Bd#aB}MDFzPV;EOLxr#mdT;w}}cDK61-'
        b'PNWx63yHkv8^}_|nUm#5Z0C`BX;QuKTgk`1A7lluT<0)K)Dc?OQxZ-}b+1&!<PJfw5LcHA)w44!p!a!{Xb`(5h3@-{8y^kt#TeV-'
        b'3Kqzz~9^>q@I4PDIt?WX~h3Zyk>>O(~NzC*x@KmuRV--38FpXF}USWWlM86_P5NDr*wB#OHX`{lxAS36G#-'
        b'9ggqf>;WmgPXu%$Uq9_Po~p953{$EvPK^d3KW&BBQEdH%1ESW&vRJZ^-'
        b';iS!5uFDp~i6E37~HbbdMWrYHd(p^)XcWeyOr9X;!EI=bwg53P+Y7_;67spNW46|3fJjqGZbbJ>i>+9PJvy+s8|Q&%o{njRgxBY7'
        b'!#F~|l~s%qmOTx~;L4Q_5C{g`sxp$%@1$`$HncD<L<IZ|vrmrAQYUnwqaXM5R$e!tKD!BU>ta|aJchp%3~-'
        b'p^{PQuf@Mr(&*;5Ovu$dK{bzMXYTFGE5T7!PmL<y-!ke$6fHdD7iwdFvrq@^*xq;#!iK{9aWmCTR{=7kvCkRF7s4^i7ZQ0*^G-'
        b')rXVZzOoO~|4PmdFiXf798_|ug6u(op-U1T*#41(Xdu=(+cGOfrt|KqVQC)A4cn&d)#$bLI@?0@{a-'
        b'mbCyOAzkHc+Za=B29NXNaik@mIdmPtF6eYBEI=B41OdIxN6irg+x`ud7kI7pCB65hJlABg!RWFdy)fjBp2FSfPJI?}++rEZI)TI!'
        b'lqkKqe4`dTHP++z$6PT*Ji~+25?&g$S03%kMN@_&aDrp&w#F|A0B^w`^hk=(f&(`xk<z5)l)n%1d=JD@tNjIIa2-'
        b'tP0;w4*E~%q1thxJ?X45P+RYsEmQPTZ1(p-'
        b'JB04#c<^~JIvcz@^J>5&T6)4#&{Z27)PV&cs#cLIf}O4ehgK;aitRXSODKtGy3URRf`NMETmOe1JfuOe0yi$x6wn?n>d)T}e&`4s'
        b'gIn%tJM`=Z>qcdL<P{rgmys@`s)Ka)lSq%5sAzzja<w90ZVnQHUI1_wC56Gb`=53o-'
        b'2*!~pN>8wfp_>H)f?`wxwnf~yXM?(slxRkLFljbDwafKECcJ93Y81~=hpo1=72(Uo#n?&2V65zdj!LkXDs6y4Aefd8Yhuh<FQ7^+'
        b'I41{dB#i-'
        b'jS`FnR^tOU0v8DoH=MieY)t2Oxu!Zs&L#&uZ(0r;{eZ|KdGe+Ye7>jQr~XT%mB^XK$EaN9lH#h19;#6OHDAdp&m_lT5i^%3w$&xi'
        b'90MPzn12VS-A4b-'
        b'xTX~x_D|HE!xvAUZWS4b(BJE0jnm+Y@(PuI;(wV=#%EvIf6d!)>J4V~i}%~`49~#k03d4%2^%N=J2Z#WudugYX^V_1G#Z&*t=2Vb'
        b'Kt{amS8^>@0Ft_(NpYm7#dJisa{xc6Fp|1m!6?gbfvMc={NA@XE#<=A8i#JV%0gQUfD2^8uF#<>C+`rFo_<7ZH4E06RAxGTDu(Kd'
        b'Ykh1^+uc=81FO*zY-coao2aQMlZ@9qQWp{(yl>gX<#6a-'
        b'T$pAeh|%`2JV6PLs<vZ&k$|ibvD?w=#)3tO%n7tG5xwjcXH<&OfP3f_2z-ha^&7!*o?MkE;Z3iB-kgZ6z7ue3<LdAto6SBn0ut(g'
        b'k`Th|pttwR>R(pG!$g{-wa~9zUU+L<^z|g`XKSg7L~pJ26ldONH8X2#IddditLZ_i2v4&7Cl?=1#_vbdPlNW-wAK!m@uarF>8H`y'
        b'UsJpBWQJ@WoPMn|H~2?%!Q521`qIV+JG2j8I-3TdN8YS->$&?HGxh#`>0Qix6u5eMjp{zurF$mW&@i?-'
        b'IJbt|jX_+WGqn}w9;BW3`;^K}2IXw=-fjCRf!hoiE@fDk^-${RuC1UYZuqgLc5xy8<k@x_*4;1*HdL9q(5>zZG<W<cq-sSJ)7MVu'
        b'D=|A%nlOS&HpDt8G$?<wa&gNG-3!%Zua^mAKcSd@!)RENN<*G$Y`)3^DXsgA&FWRtsI#a;$ssLEloy(6wDFyDO-'
        b'1gmD{`+Y$<0|n#+(K!?&it-'
        b'SZiy=LhA?~;<_zE$SqyK0C825sq1#PiGNcx+dJ5xw7V&9&2wM(yPIUTtwl!<cB<>yNnHvXgW&;PGd-lI|7A2joqW-yvC-'
        b'0M7w;3~lNLd)#OhlK5<a=%MG_|<FB>gCVDVuVe0=XDcV@Qtn>R$Ge`-'
        b'BUtbT4ARsl9yU8U^K9wEr0_8zLc>G}#O6FxPXSKNAhC;M(?aHfIL|2R0?cS8;Q&|d1RR&DuHT@3wTEH4VgZXFV4lD^2LFXrZi%8O'
        b'-fI}v76*O-'
        b'OeHo`hPckC7PQeQjjlDqpF@OY>HlXyMPtZ@8bEB7equNSi(?*+|G8Uf0&UU;7a*tzg~G$2^_a{TLf@@4$wK|Xpjuz@NU>&FK!1Rk'
        b'}5+_`~b93ZjFMaHB!$%t7Ux3j)girR<q4E17(;4=)63Qr}@>dHl7p#PV}l$Xj0ZX4}3OY0hXMcBTmsmbkLH#8d?fFg56vvC>@B~J'
        b'6cJHocubX)l&r?(>+sK9mp2e=DXrv'
    ),
    "969d9cef2832b5b8ec243ef275de5e63c4e820a2": (
        b'c-'
        b'oy>ZF8GQ68^4VF~?S2p^JoN=gskkt0EFkxX7TDWM>nvi$Z8*vq7L^kZtW&{`+<J%pj1Q*g02XGt5kPPfx!*J%eEw{eHK1#4e6{Z0'
        b'KFMtl-'
        b'f+&(aOcGu{<9dCB<wDlbZ2SZut`SR`1!;zd;EMTcelmKSVN!lY%Ilvb;CF1TRj4QI)6xh|tw%87J*!{e`ANmtEgQ8p)TKoH-'
        b'r*0VH;S-go;e(*I((^ftcyts|ZB+rD!eBvc13`Wk#>#$SLcg{L&^4l;eIRlb{XV6;~(LBknS)4DIz(iQBZkMQw8+KQ~PyuU-'
        b')3r!$IWSJLG6!McT_Q@H2O7!mGCpUEJe|Y3TZUn@7Dc{fVYpbA>w<?NtPiyU^Rm2@BDVCa;(8Sog3Bp!o~Ase0ea4y|97o==TXVa'
        b'WXY>8)$TC-{TJ+k9Cs6mn>3l}Vd5q_?BMUCm#;M2KSiGD=Um8XtEj9`8$nYKDY$+TAb<6|o~?>J=Av3n$(O4|lJZt-'
        b'9J~vr6J|5hxIOBDZA59B-x(c7&3tyNACpWZb8fU--T;UHokdH2!tl3M@KqYcTvEXCU>u>*w$>}K3bPFwFK8fa3X}Z4wVa{nOx&kX'
        b'>OMkg90XG!gK991{>cGM8AdY@bl^@J9sN8ji#%n0o`K;Xz^+6G$VWQ|ObJHr*qH`nm_}p|n6WB2njY`=jt^3>E&PkKddFRAYRk7)'
        b';?QV~JRjy7v)-#WFJJTM_3`uP^N7!*S1*s=yyCOxuaA!3^xnKYJbu-Sd%a_$_0I8q7x@`}5C-'
        b'FcI}YKY@A!Rph)?7VAvgv$z$d(^8-kQRHmA<yV|aExb*5fGFUGDjKC?f&6Qk7+1};!7xCIWgf~__S<I?GVxx!z)?wj!H?_TG{>u-'
        b'O2fn|@J3GIaO$?>M4@BTgw&kkP_AKU~KV;p<|rW5bI?+o!B?A-*py8d+hIUIUtFcH}IKez*<(_-'
        b'q!csC9{!ji^rKk)nB&>e)MaWHlJBr&o@T58bg(3#>Y9O%7p!^t!l)k$GHbbojI=TjhqgK_RB*Zt`F1Dxl(pGX`J)?b@<7P!BM{b4'
        b'ZKGKZ(L!1rLIjc+Yj<iPXa)B5FVoc>23<_;#H{oyclfV>oj)do1ED=j*VtMMeZpg{L`81l)R`k<^(@c~@`iJif;wk=yl6{HPLi7V'
        b'0>1rrp!$(OXyAf<MSrXa<St~(;}!*hS?4J*abD`jVOl4M5HvExr*OLu6i;YfDu{&wz--P$ZkFz`>k@flep=(g3G^92*pf}0q%IxG'
        b'?4JSptcC>6YYLd45rb5e0hvPBL%frG6SW0={l`oIy_MaE2gZB0UNGVsPGPOwB7F7r8Wvt*$-Fb)h@HFE5}Z;otJqB85NV-WKtV;~'
        b'_mkovN(rW}Vo<~0XuWkGa6e?SQ%Xo&BU*&6Z>Xtmd7|75-U7rkCv$_*)ruSy2SR}^`1vbz@2gVNHvjLq99U2DC-'
        b'T99udAo7+`22qiEAw!f!8}nkyGc|$zo4q)$5swmB`~`LqTZn%B-'
        b'ck6@8H7{s45FfQHZt1#$_F;f6=+}QD+|+2B65hjOV|nGwGGi<(2Ab*dMCY}(Om78GXe{~v+^ei$0*a$RILn>&H^pvi-'
        b'q7|7@!*FLo$7ow(np(*<HHY0!cO!IyIa60a>-x-'
        b'Vo9Wb*Lv>wso#(ZdYaNv_)i2(u~pcMDiDhy?TE1`qksxrRjs;Iv0*NblweJEqZjPodlCtINN~vDNmWD`3yP{Oqer+S_XTDMq{GEz'
        b'|?lz;#mw{U>cE#lLWN=jLnQcdN>aIts8znPp-Mp-Un+VLjQnl>iJKX+z%jZd63`+mCnUFEm6D*l32w$+xp?9vC8jwA#Qk@TKt})j'
        b'dime#-g*SR+eA_j{tw&%2zNjULzV?<$yLf^{8dcHmgVo8m35~DrkrB9YzD}q#dSFMLx?*d;%n7Ty06k(TY%FzAjhm(w-'
        b'LRizUC;k7TUEHk5-H679ig`>@yRNE1?lk7)kFJXl7CVn-'
        b'?a;0z(UvujwAU>{s)eSrKpo_fxZLJ;8Ck{w#?G~p?rVKCP;1sIx@5kMg@f|M;lA%Ke2eo0MR(#UbMWiWy839=kk@k0$0<s1ZUYum'
        b'(L1x(be#<)if0D!<C@Q0tbmT>A|@^5-xgQjvc!q_3{%9M)!ZZwqL&2Xrue19Esz>}g8K$-'
        b'r>UAz7J8?_OKlAUaU=$0lR#zk_EkPdKS*gFnihU8f^{uwhuqZ+!9yIIlIv?2HKt+<w0K^=zgz{yV<ISbT+?=i*{rMOD~>Pq%9aT&'
        b'IOWQZKLQAgNlv$yOygzg3{{Q1f^9Y%p3gu;=RI7N{>xssBYKo*T?Z#GB+1dyX#*gpLq=zMTK8hU*P@a?JR4z;b+e<aaMU~vV~$#e'
        b'v}pR8&i0XhX$Gi4;mpHV6C4Y@cLp_s3s_$fu0=GWJJUUf8~j*J~Cq=isUgJgh1Z@|;an@vqPSaXzZOkB6JF}10<k4hUT)Xv6zM+s'
        b'*hz-'
        b'j=AWPDN)lNvKz6s%4uLay;jS4Z1CPD`$hQ#!b+3r(bSOfbghz7KqHi34wfsb+xB=*XY(;oSe|2cLX{JWbKBCd=4`!=U^?FMrZfDd'
        b'S@W1L0u;Ai4jcsZ}k!R{7PIAqHGzN73{r*r~V*5cqwK*DpHwiZWjbmhn3VVYx^k5Cg7Lp%yf}OiID9W;xI$1Ei%=9s|e|4i$biU{'
        b'Tuufk0`9d~knVkXF@Fp0pB4jFKzB?TH6vfj_OSC(hSdS=;@G?Y?0Qs9Bl@*mut3WErJq6;!DMW9s1%zJlbdU%h3APu6|^bARZ9z~'
        b'>EFWnjIe*oaO&PvX)<)3otdN9oX(e>ze|dn-Zb!2nbJp#R#4tF<b29Qx`p0&0(JbAQutTgeXF4<t1W8-brl7D-'
        b'HJNmRJh&^<NLpwXuGN&|zc<NdMH^d1;4J9cJljc>O?-lw39v_YVrSfrze<ao}xexmaUP{KYv8f4U!Q-'
        b'u+w9|ba3(I(BKxgs&o<Moo01^*3!^F*a16;5?_0#&GKRsx1C%(l)x=uN6Cl!s}?w+7&+cP5^!S@ZRBB}~l`%q=g<5Tmuibb<pQLC'
        b'7y`)9B!OPmITGhGzm{B0+0KhR)Q&EXoxAtMK=_Ty&2?c@4xZb;EB#A`xO8gf6S<XL1zf2jJ2YDRs!utLD!aB(Gkuf3d^fk^b`}d^'
        b'8N+SLi5~`$cD<<}$j6umPx7m6&-'
        b'6=+tICYM~`bDWIClOrrp$k~Wg;+SdBOvJt`h$%CM%+0#Tp1P1nDhm_%&%?|gvr0`Y*IW(I~aHQb54~amAb#`|HJRxO%#gk+_2p3t'
        b'jqI2}9;AoM_{8!kUG@V89*MkyD8tL*_qQWLrs9ehNc4z-'
        b'^V{ogaD32;16d#U*;qaYP;ZtcWpyW##*3llIh1GF|SCeec?>m(ic?LEQw#`k+wx+elp#c8mvp<0vc?`OhsHy2kW&cm+hW|_gzgGD'
        b'-z{+L?fPeO9TPc+C1gZ_*S=Ss8sjS-'
        b'C=>7EgB;Ke=ZvYX|n|?;<b>=ith>D?GF7%=aQ%E!!*|l(BhI&i!7}i>>({vd@0&8S|M`Y9aa^QxZf8h+hK~pd~slnV<35OZ2-'
        b'H?sUKnaDmK=?z>eM_A`AqgIz$OGz{9Lmm!<klR>7_~=HMvqEcp0jLElc4%0=dz_wbX7S@rU+HiA^evX`=e+pv#tGLp2a9R=eBHA='
        b'NKgM+h)LglE=~dcic{86uIE4f~C}Bsz?nGF<*4lkPef#UtH%p-6R{6kKaFvss(lB?_gwT0kU=3J-'
        b'oU!q7qOIgmg{r(X}b#3WIkOcYGlaZmS5G(;nbHVt}W$F!&e6<r?;kaz9(;BB7hG1Bsu>f73jM0kpyJe64_Sg|xvYBYA4Uvug}Uv`'
        b'fD-svjsvK;_%u4VIB-F-BpSt6+pAswmjoLIkx$vTiG%1`5Zs;T@||U<GH^wJGgOO;<zcWO-'
        b'W<HO~jg+P7{B=CzE%WNsUAY~3F9EPdBx-5we$n`5^(m?#XqHTNi1St3m$VXONxJ*wJYFk-thow|3mY8bXCXFNiCw|7mYqtqAD2H3'
        b'LEY1EslODR;AoE?UDxuHVmJG!nNnURCndCF27=2un|lBw7jo;tDutG}s8tuxSZp5lrh>L!1t6S$DPzTp%22KMmDd+P_jTZegamRd'
        b')B!!LJ%rYvCy$H@^ts14*5GQ^20OhA0d@;en8e(K2SCSRflAT7MJq;bN4M|!$^ak8!U&>K613d;>lp_woRUxP*JrtCL%PdOTZvcn'
        b'MF%1c>nQ*ADnvm=P4+iCD_KP?U7Rr1Jzq8-cK>G&M)z>M9a4!ViKJS10z@|V#yKkllJ2D)giT{+f57-'
        b'Q@fzqF_tvD!HYwf8aei{6`8Pg;RI+xVgUO>k9bOUL_o$ZYO`<Ofg)P29ssYTb1JgD^>&oC+vg@BNuI^*=cN`^I`IAi7(=;MS9!;h'
        b'p*N@Fi_Ss$<|IC6zo?ZHP;;kpfBcJq7~EfZsh}cql!KDyr%<jc)i|&sATYfQRF^6hd1214Wl~1@e(cvv9v3o(4mC`#;5t-'
        b'wO|~*DKvt-VfY}tvr+`0dxVpWisdZ&5Nu+s;FRA2hh?58unA0(YXG68bIualh0>E&;M8>il0|tQm)n6Qr`V4JE0VBA0h5D{s75#>'
        b'*EHd1(=Am+xr)3KNfN1d>#f+Yy=nXc;bC=>&L1bKZ}WqO}%D%uo9y3RewEW`O%Wkr+V@!er198Nw#q}1IxyXZfOH^o^nW`RQx}|)'
        b'SG6HNAI>_#c}TlKZz0Rg?v#iSF%zT^rhAVMQ?3Y^bw34XyFGm`-khQlRl-A3jW@ZMY;y--|x<awGf*u)_hP!S#GwQBVm-jLaqet)'
        b'a|cbyB*1*G~Mjg`rC!=);3j-Mc;ji2hRekG3!hkx$^5}lw@X9T;CG5P&4U5ssIh@55O#^xTe#h5%riLd0Zqbl-v%(c^-'
        b'#hyEfB`=77=E6w|1_S%aO7=;YXjn4A|pEa@zfX2Nhmp^6B|D=~aW!c}zuD3U&f!t*W&g}WhUvJtRS_a3in6wsgIryia^2tG|hyq;'
        b'6+B&@d^cW*lv-qjf=1soWw(F=YhRTVkacLNYUo3%?NG%mwZDyZF<?M77mbnE{Ke5(S_h7I(U=AD~OEt+;|)FCfGwr9Jw0KwkIj4c'
        b'kv@i0Om-'
        b'};yuB7TslJW8_lWxSrI5HZC*jWin<_F8D_f`M(lYulyDk2z_YX^hU_4ZX<+cYr|;N)%NP)itkh?r7{@c<v`W8U8f(rmpb-'
        b'=`0V?4VU;pTEGuL(QffYR4nOhvqrA$fja@eFhuJNLxR^~h|U#;%1ZYvlw1$E{|}<u!^r'
    ),
}


def historical_cc_bytes(identity):
    data = zlib.decompress(base64.b85decode(HISTORICAL_CC_BLOBS[identity]))
    assert identities(data)[1] == identity
    return data


def canonical(path):
    return Path(path).read_bytes().replace(b"\r\n", b"\n")


def identities(data):
    return (sha256(data).hexdigest(),
            sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest())


def build_derived(manifest, work, patch_count=None, newline=b"\r\n"):
    work = Path(work).resolve()
    paths = [r["package_path"] for r in manifest["files"]
             if r["install"] == "v20_runtime" or r["role"] == "LAUNCHER"]
    if patch_count is not None and patch_count < 16:
        paths = [p for p in paths if Path(p).name in ("finam_live.py", "finam_execution.py")]
    for name in paths:
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(canonical(ROOT / name).replace(b"\n", newline))
    for patch in manifest["ordered_patches"][:patch_count]:
        source = ROOT / patch["source_path"]
        local = work / patch["source_path"]
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(canonical(source).replace(b"\n", newline))
        subprocess.run(["git", "apply", "--check", "--", str(local)],
                       cwd=work, check=True, capture_output=True)
        subprocess.run(["git", "apply", "--", str(local)],
                       cwd=work, check=True, capture_output=True)
    return {name: canonical(work / name) for name in paths}


def raw_git_blob(path, cwd):
    return subprocess.check_output(
        ["git", "hash-object", "--no-filters", "--", str(path)],
        cwd=cwd, text=True).strip()


def launcher_without_worker_exit_logging(data):
    data = data.replace(
        b"# run failures: bounded worker-exit.jsonl with safe metadata, separate from live-m15.jsonl.\n",
        b"")
    start = data.index(
        b"$instance=Join-Path $root ('robots\\'+$robot.Substring(4))\n$workerExitLog")
    end = data.index(b"need ($env:OS -eq 'Windows_NT'", start)
    data = data[:start] + data[end:]
    start = data.index(
        b"    try {\n        $ErrorActionPreference='Continue'\n        & $python @params")
    end = data.index(b"} finally {\n    $env:PYTHONPATH=$oldPath", start)
    return (data[:start]
            + b"    & $python @params\n    need ($LASTEXITCODE -eq 0) 'V20_LIVE_MODULE_RETURNED_FAIL'\n"
            + data[end:])


def old_launcher_bytes():
    data = launcher_without_worker_exit_logging(
        canonical(RELEASE / "pg10-2-v20-08-live-launch.ps1"))
    replacements = (
        (b"# PG10.2 shared isolated DPAPI launcher",
         b"# V20-08.4 shared isolated DPAPI launcher"),
        (b"# Existing owner authorization remains bound to its original approved source.\n", b""),
        (b"6e6443369f90686d98ebedb8d36d49022e0f100c",
         b"0fc4c454d55f37e4e87fd74e3370cbc1ad83b53f"),
        (b"10700801deb36471f295f1a9ee9cd61c53162f93",
         b"5d30270d3936fb52f58a61aa3abbf070d7df6b57"),
        (b"    $relative='V20_TradingSystem_M15/v20_runtime/'+$spec[0]\n"
         b"    $actual=(& git.exe -c core.autocrlf=false hash-object --path=$relative -- $item).Trim().ToLowerInvariant()\n"
         b"    need ($LASTEXITCODE -eq 0 -and $actual -ceq $spec[1]) 'V20_LIVE_MODULE_HASH_INVALID'\n",
         b"    need ((blob $item) -eq $spec[1]) 'V20_LIVE_MODULE_HASH_INVALID'\n"),
    )
    for before, after in replacements:
        assert data.count(before) == 1
        data = data.replace(before, after, 1)
    needle = b"function need([bool]$v,[string]$msg){if(-not $v){throw $msg}}\n"
    blob_function = (
        b"function blob([string]$p) {\n"
        b"    $s=(& git.exe hash-object -- $p).Trim().ToLowerInvariant()\n"
        b"    need ($LASTEXITCODE -eq 0) 'V20_LIVE_HASH_EXEC_FAILED'\n"
        b"    return $s\n}\n")
    assert data.count(needle) == 1
    data = data.replace(needle, needle + blob_function, 1)
    assert identities(data)[1] == "e1de4aad7a98cdc84768c1811131c3ad079d7d90"
    return data


def previous_runtime(manifest, work, count, diagnostics):
    """Derive the exact old worker pair and matching launcher from reviewed patches."""
    modules = build_derived(manifest, work, patch_count=count)
    launcher = canonical(RELEASE / "pg10-2-v20-08-live-launch.ps1")
    if count == 9:
        return old_launcher_bytes(), modules
    if not diagnostics:
        launcher = launcher_without_worker_exit_logging(launcher)
    for row in manifest["files"]:
        if row["package_path"] in modules:
            pin = manifest["base17_files"][row["source_path"]].encode()
            assert launcher.count(pin) == 1
            launcher = launcher.replace(pin, identities(modules[row["package_path"]])[1].encode())
    return launcher, modules


# Compressed BASE+17 differences against the three pinned CC sources.
BASE17_CC = {
    "CC_UI": (
        b"c)KZsv-s`YT?zmZ6b8_}%>FlHM^lu)n2|R*o>4sM-p_f6*hFk1HW8bMO~fW*6S0r6jEUGpY$A3$gNRMUCSvE!iP%JJB6b`^Y$A3^"
        b"iV(4h*hFk1cALN^ViU26*hFk1_V{}Hq#Y5Ph)u*MViU26*hK8{X^7ZFY$7%hn}|)sCSnt@iP%K!6GZHfkIX-%ZUi<08-"
        b"b0$MqqCd*yLyO^JVfgYAwvDwPdQr_h8S*S0&1|);uSTlg3Hoq;b+XX`D1p8YhjD#!2I(and+x^<qvMCykTFN#mq((z28G0%T)p4F"
    ),
    "CC_ADMIN": (
        b"c)Pd83{~yiK?=e!5Czb?cmi!|(i|sE&HazyqAD&_gbJ4S{TmGY8JNvGAbt_QTP1!|9jBZ_AM5ED`%<Qwb2|^Iq^`CwhIkoD7eYh)"
        b"B7S#E{9<x3xtLr`E++T>4q$RIxsNhnaxuA>Tukn#*)h48Tud$|7n6(0{g%mPxH4QBt_)X(E5nuH%5Y`4GF%z13|EFL!<FI6aAmkM"
        b"Tp6wmSB5LYmEp>8Ww<h2Z(+DDuRFt);mUAjxH4Sd_krQcaAmlz-*9E1{?0%}gd#!_p@`7e+kyz4F9ss?DTvVJMCdj}I1C&H4g-"
        b"gQ`!fT_eq+C_+J1wv%^2Gi3*7jl"
    ),
    "CC_CONTROLLER": (
        b"c=^#Jiq7rb!3lsc3_#Ig^wJeNmir$B5iBSbidAaf068a@{5KIy38n;7f+@k2U`jA0m=a70rh9<`S&A%0mLf}$rN~lbDYA4#"
        b"vXrz(+9U0e_DFlAJ<=X&kF-bHBkhs)m^4fp(jIA#v`5+_?UD9Kd#)PN9%+xXN7^Ipk@iS?q&?CeX^*r=+9U0e_DFlAJ<?uS"
        b"X>VTI5WEU@N2q&EsLOf#^*Xj^Db}Tmy>T&EAROs)!|s&C*1*=l*1+!Cz?QX^wU)J(wU)J(wU)J(wU)K+lC}O%vs(38^;z{<"
        b"^*Lzu`L3t@NKRQvSxH$*SxGraNx3!IE7v=Cu6G6LDHKi"
    ),
}


PREVIOUS_COMPLETE_CC = {
    "694dd883704c188f62338fd43893092ff9094e58": (
        b"c)KZsv-"
        b"s`Yy9od=2nE1ZLiQiVkpe05L((UlwTN0jt`f0{*hFk1HW8bMO~fW*KVumav5DA3?7f4CO~fW*kKsgYA~q4b7ZIC?J(D6tY$7%hn~"
        b"1$9u!-"
        b"12Y$7%hn~0si_e|Omv5DA3Y$7%hn}|)s&aWY26S0ZdL~J595u1oj#3o`Bv5DBr`b6xrh}cAIA~q2_h}c2IE<|i1_C>@7Is=`7&Om"
        b"3NGte3640HxM1D%1+Kxd#c&>83qbOt&Doq^6kXP`6C8R!gj208<sfzCi@pfk`J=nQoJ4Rmh1?-c+"
    ),
    "39690f6b339bc977ac650324bb26548e49ff9ce2": (
        b"c)Pd83{~yiu?YY$2n4`g+<(Y48e(Ia##=yM5agQ+#4q9(@r(FH{4OPaF}avrOfDuDlUsEFlZ(l{$AHPj<YIC$xzp~LTud$|7n6(0"
        b"#pGggF}avrOfDw3W?^zMxtLr`E+!X~i^;|0KK}uei^;|0VsbILm|RRQCKr>7$;ISiaxuA>Tud$|7n6(0#pGggF}avrOm0TU<o;)J"
        b"F|(Li%q(UWGmDwU%wlFSvzS@TEM^uni<!mDVrDV3m|4s$W)?GxnZ?XvW-+s!nLXOGiQ)"
    ),
}


def previous_cc(row):
    decoder = zlib.decompressobj(zdict=canonical(ROOT / row["package_path"]))
    data = decoder.decompress(base64.b85decode(BASE17_CC[row["role"]])) + decoder.flush()
    assert decoder.eof
    return data


def base17_bytes(manifest, work):
    launcher, modules = previous_runtime(manifest, work, 15, True)
    result = {}
    for row in manifest["files"]:
        if row["install"] == "none" or (row["allow_absent"] and not row["accepted_installed_filtered"]):
            continue
        path, role = row["package_path"], row["role"]
        data = canonical(ROOT / path)
        if role in BASE17_CC:
            data = previous_cc(row)
        elif role == "LAUNCHER":
            data = launcher
        elif path in modules:
            data = modules[path]
        result[row["source_path"]] = data
    return result


def previous_complete_installed_bytes(manifest, work):
    result = {}
    derived = build_derived(manifest, work)
    for row in manifest["files"]:
        if row["install"] == "none":
            continue
        source = row["source_path"]
        expected = manifest["previous_complete_files"][source]
        if expected is None:
            continue
        if source.startswith("ControlCenter/") and expected in PREVIOUS_COMPLETE_CC:
            decoder = zlib.decompressobj(zdict=canonical(ROOT / row["package_path"]))
            data = decoder.decompress(base64.b85decode(PREVIOUS_COMPLETE_CC[expected])) + decoder.flush()
            assert decoder.eof
        elif source.startswith("ControlCenter/"):
            data = subprocess.check_output(["git", "cat-file", "blob", expected])
        else:
            data = derived.get(row["package_path"], canonical(ROOT / row["package_path"]))
        self_identity = identities(data)[1]
        assert self_identity == expected, (source, self_identity, expected)
        result[source] = data
    return result


def historical_installed_bytes(manifest, work):
    derived = build_derived(manifest, Path(work) / "base-plus-nine", patch_count=9)
    result = {}
    for row in manifest["files"]:
        if row["install"] == "none" or row["allow_absent"]:
            continue
        if row["role"] == "DERIVED_BASE_PLUS_12":
            data = derived[row["package_path"]]
        elif row["role"] == "LAUNCHER":
            data = old_launcher_bytes()
        elif row["role"] in BASE17_CC:
            data = previous_cc(row)
        else:
            data = canonical(ROOT / row["package_path"])
        result[row["source_path"]] = data
    return result


def base12_installed_bytes(manifest, work):
    derived12 = build_derived(manifest, Path(work) / "base-plus-twelve", patch_count=12)
    derived13 = build_derived(manifest, Path(work) / "base-plus-thirteen", patch_count=13)
    result = {}
    for row in manifest["files"]:
        if row["install"] == "none" or (row["allow_absent"] and not row["accepted_installed_filtered"]):
            continue
        source = row["source_path"]
        if source == "V20_TradingSystem_M15/v20_runtime/finam_live.py":
            data = derived12[row["package_path"]]
        elif source == "V20_TradingSystem_M15/v20_runtime/finam_execution.py":
            data = derived13[row["package_path"]]
        elif row["role"] == "LAUNCHER":
            data = launcher_without_worker_exit_logging(
                canonical(RELEASE / "pg10-2-v20-08-live-launch.ps1")).replace(
                b"10700801deb36471f295f1a9ee9cd61c53162f93",
                b"bbfe328ad4022efba9ce1a95a8b8b5dfcbcbded5").replace(
                b"6e6443369f90686d98ebedb8d36d49022e0f100c",
                b"40ebb639cb012700e5d347ceb74fb6e2404c9607")
            assert identities(data)[1] == "1f5394203aab6c7c23f7dac95dc1ede99c871f25"
        elif row["role"] == "OPERATOR":
            data = canonical(ROOT / row["package_path"])
            start = data.index(b"# Open active logs")
            end = data.index(b"function log-attempts", start)
            data = data[:start] + data[end:]
            data = data.replace(b'    $stream=open-live-log $path\n    try{\n        $reader=[IO.StreamReader]::new($stream,[Text.Encoding]::UTF8)\n        try{\n            while(($line=$reader.ReadLine()) -ne $null){\n                if(-not [string]::IsNullOrWhiteSpace($line)){$logged++}\n            }\n        }finally{$reader.Dispose()}\n    }finally{$stream.Dispose()}\n', b'    foreach($line in [IO.File]::ReadLines($path)){\n        if(-not [string]::IsNullOrWhiteSpace($line)){$logged++}\n    }\n')
            data = data.replace(b"read-live-log-tail $log 10", b"Get-Content -LiteralPath $log -Tail 10 -Encoding UTF8").replace(
                b"read-live-log-tail $path 1", b"Get-Content -LiteralPath $path -Tail 1 -Encoding UTF8").replace(
                b"read-live-log-tail $sourceLog 100", b"Get-Content -LiteralPath $sourceLog -Tail 100 -Encoding UTF8")
            data = data.replace(
                b"    need (($up -join '|') -match ('v20_08_4_switch=ARMED_'+$name+'_(?:BROKER_CLEAN|BROKER_PROTECTED)(?:\\||$)')) 'V20_08_5_START_ARM_FAIL'",
                b"    need (($up -join '|') -match ('v20_08_4_switch=ARMED_'+$name+'_BROKER_CLEAN')) 'V20_08_5_START_ARM_FAIL'").replace(
                b"    if((exact-task $name).State -ne 'Running'){\n"
                b"        $flat=@(call-launcher $name 'readonly')\n"
                b"        need (($flat -join '|') -match 'v20_08_4_positions=0' -and\n"
                b"              ($flat -join '|') -match 'v20_08_4_active_orders=0') 'V20_08_5_START_REQUIRES_FINAM_FLAT'\n"
                b"        Start-ScheduledTask",
                b"    if((exact-task $name).State -ne 'Running'){\n"
                b"        Start-ScheduledTask")
            assert identities(data)[1] == "83cc20df33abadf0895bb42bf9508de8ab45c08e"
        elif row["role"] == "CC_ADMIN":
            data = historical_cc_bytes("7d324a3fdec616e6050aed3a7d3b5c24ee9f9c8f")
        elif row["role"] == "CC_CONTROLLER":
            data = historical_cc_bytes("62635924eafce66313f1020ecf1258c23c3e44f4")
        elif row["role"] == "R070_LINKED_SLTP":
            data = canonical(ROOT / row["package_path"])
            data = data.replace(
                b"from .tp6_protect3 import (\n"
                b"    TP6Levels, TP6Protect3Unsafe, ProtectionReview, sltp_tp6_fields,\n"
                b"    levels_from_finam_fills,\n)\n",
                b"from .tp6_protect3 import TP6Levels, TP6Protect3Unsafe, sltp_tp6_fields, levels_from_finam_fills\n")
            for marker, following in (
                (b"def _documented_session_gap", b"def review_r070_protect3_m15_boundary"),
                (b"def _replacement_window_open", b"def plan_r070_protect3_cancel_first"),
            ):
                start = data.index(marker)
                end = data.index(following, start)
                data = data[:start] + data[end:]
            data = data.replace(
                b"    if (not isinstance(bar_open, datetime)\n"
                b"            or bar_open.tzinfo is not None):\n"
                b"        raise TP6Protect3Unsafe(\"R070_PROTECT3_COMPLETED_M15_NOT_ADJACENT\")\n"
                b"    if bar_open + timedelta(minutes=15) != boundary.at_msk:\n"
                b"        if _documented_session_gap(bar_open, boundary.at_msk):\n"
                b"            return ProtectionReview(\"SESSION_BOUNDARY_NO_CHANGE\", None, None)\n"
                b"        raise TP6Protect3Unsafe(\"R070_PROTECT3_COMPLETED_M15_NOT_ADJACENT\")\n",
                b"    if (not isinstance(bar_open, datetime)\n"
                b"            or bar_open.tzinfo is not None\n"
                b"            or bar_open + timedelta(minutes=15) != boundary.at_msk):\n"
                b"        raise TP6Protect3Unsafe(\"R070_PROTECT3_COMPLETED_M15_NOT_ADJACENT\")\n")
            data = data.replace(
                b"    if not _replacement_window_open(boundary.at_msk):\n"
                b"        return ProtectionReview(\"PROTECT3_REPLACE_WINDOW_PENDING_NO_CHANGE\", None, None), None\n",
                b"")
            data = data.replace(
                b"or not _replacement_window_open(m15_boundary_msk)",
                b"or not 10 <= m15_boundary_msk.hour < 18")
            data = data.replace(
                b"    alone authorize cancellation of a real SLTP. A documented session break\n"
                b"    returns no change without evaluating stale OHLC. Returns a pure review only.\n",
                b"    alone authorize cancellation of a real SLTP. Returns a pure review only.\n")
            assert identities(data)[1] == "4cffa8bb8dae684bb89e3f296fad24dc03042fdb", identities(data)[1]
        elif row["role"] in BASE17_CC:
            data = previous_cc(row)
        else:
            data = canonical(ROOT / row["package_path"])
        result[source] = data
    return result


def materialize_package(manifest, package, work):
    derived = build_derived(manifest, work)
    package = Path(package)
    for row in manifest["files"]:
        data = (derived[row["package_path"]] if row["package_path"] in derived
                else canonical(ROOT / row["package_path"]))
        path = package / row["package_path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    for row in manifest["ordered_patches"]:
        path = package / row["package_path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(canonical(ROOT / row["source_path"]))
    (package / MANIFEST_PATH.name).write_bytes(canonical(MANIFEST_PATH))
    return derived


def installed_target(root, row):
    root = Path(root)
    source = row["source_path"]
    if row["install"] == "v20_runtime":
        return (root / "V20Lab/pretrade-08/live-runtime-08/V20_TradingSystem_M15/v20_runtime"
                / Path(source).name)
    if row["install"] == "v20_stage":
        return root / "V20Lab/pretrade-08/live-08" / Path(source).name
    if row["install"] == "cc_panel":
        return root / "Control Center/v20-preview-d80f2446" / Path(source).relative_to("ControlCenter")
    if row["install"] == "cc_controller":
        return root / "Control Center/cc07-operator/cc07-v20-operator.ps1"
    raise AssertionError(row)


class ReleaseTests(unittest.TestCase):
    def test_manifest_base_plus_twelve_and_deterministic_package(self):
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        self.assertEqual(manifest["baseline_commit"],
                         "568b339a1bb3ebc3f025d74762ae66c344278be9")
        self.assertEqual([row["order"] for row in manifest["ordered_patches"]],
                         list(range(1, 17)))
        for row in manifest["ordered_patches"]:
            data = canonical(ROOT / row["source_path"])
            raw, blob = identities(data)
            self.assertEqual((raw, blob),
                             (row["raw_sha256"], row["raw_git_blob"]))
        with tempfile.TemporaryDirectory(prefix="pg10-2-release-") as temporary:
            work = Path(temporary)
            derived = build_derived(manifest, work)
            self.assertEqual(derived, build_derived(manifest, work / "lf", newline=b"\n"))
            package = {}
            for row in manifest["files"]:
                if row["package_path"] in derived:
                    data = derived[row["package_path"]]
                else:
                    data = canonical(ROOT / row["package_path"])
                raw, blob = identities(data)
                self.assertEqual((raw, blob),
                                 (row["raw_sha256"], row["raw_git_blob"]), row)
                self.assertEqual(blob, row["filtered_git_blob"])
                package[row["package_path"]] = data
            for row in manifest["ordered_patches"]:
                package[row["package_path"]] = canonical(ROOT / row["source_path"])
            package[MANIFEST_PATH.name] = canonical(MANIFEST_PATH)
            self.assertIn("ControlCenter/cc/v20_contract.py", package)
            self.assertIn("ControlCenter/cc/v20_flat_recovery.py", package)
            self.assertIn("V20_TradingSystem_M15/V20-08/v20-08-shallow-flat-recovery.py", package)
            self.assertEqual(manifest["files"][0]["raw_git_blob"],
                             "d922ed590c0e018d1d4e3f6ac8c1d5ef6c62bcfa")
            self.assertEqual(manifest["files"][1]["raw_git_blob"],
                             "6e6443369f90686d98ebedb8d36d49022e0f100c")

            def archive():
                output = io.BytesIO()
                with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED,
                                     compresslevel=9) as bundle:
                    for name, data in sorted(package.items()):
                        info = zipfile.ZipInfo(name, (2026, 11, 28, 0, 0, 0))
                        info.compress_type = zipfile.ZIP_DEFLATED
                        info.create_system = 3
                        info.external_attr = 0o100644 << 16
                        bundle.writestr(info, data)
                return output.getvalue()

            first, second = archive(), archive()
            self.assertEqual(first, second)
            with zipfile.ZipFile(io.BytesIO(first)) as bundle:
                self.assertIsNone(bundle.testzip())
                self.assertEqual(set(bundle.namelist()), set(package))
            print("PG10_2_PACKAGE_FILES=" + str(len(package)))
            print("PG10_2_PACKAGE_SHA256=" + sha256(first).hexdigest())
            if os.environ.get("PG10_2_PACKAGE_OUT"):
                Path(os.environ["PG10_2_PACKAGE_OUT"]).write_bytes(first)

    def test_launcher_pins_cc_compatibility_and_rollback_guards(self):
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        by_role = {row["role"]: row for row in manifest["files"]}
        with tempfile.TemporaryDirectory() as work:
            launcher = build_derived(manifest, work)[by_role["LAUNCHER"]["package_path"]].decode()
        self.assertIn(by_role["R070_LINKED_SLTP"]["raw_git_blob"], launcher)
        controller = canonical(ROOT / "ControlCenter/controller/cc07-v20-operator.ps1").decode()
        admin = canonical(ROOT / "ControlCenter/v20_admin_control.py").decode()
        manual = canonical(ROOT / "ControlCenter/cc/v20_manual_export.py").decode()
        installer = canonical(RELEASE / "pg10-2-all3-cc-install.ps1").decode()
        self.assertIn(by_role["DERIVED_BASE_PLUS_12"]["filtered_git_blob"], launcher)
        self.assertIn("d922ed590c0e018d1d4e3f6ac8c1d5ef6c62bcfa", launcher)
        self.assertIn("6e6443369f90686d98ebedb8d36d49022e0f100c", launcher)
        self.assertIn("dd55f201b3e9a92ce5fa3f927289f5a5ef89366d", launcher)
        self.assertIn(by_role["LAUNCHER"]["filtered_git_blob"], controller)
        # Reconstruct the accepted launcher/module triples, including BASE+9 CRLF.
        sets = {}
        with tempfile.TemporaryDirectory() as work:
            for n, diagnostics in ((9, False), (11, False), (12, False), (13, False),
                                   (14, False), (14, True), (15, True)):
                previous, modules = previous_runtime(
                    manifest, Path(work) / f"{n}-{diagnostics}", n, diagnostics)
                pins = {}
                for path, data in modules.items():
                    blob = identities(data)[1]
                    self.assertIn(blob.encode(), previous)
                    pins[Path(path).name] = [blob]
                    if n == 9:
                        pins[Path(path).name].append(identities(data.replace(b"\n", b"\r\n"))[1])
                if n == 15:
                    pins["r070_linked_sltp.py"] = [identities(canonical(
                        ROOT / by_role["R070_LINKED_SLTP"]["package_path"]))[1]]
                    self.assertEqual(identities(previous)[1], "99f61a4c1caaaa4a1ae83e495aecd0fcdb9b45da")
                sets[identities(previous)[1]] = pins
            base17 = base17_bytes(manifest, Path(work) / "base17")
            self.assertEqual({p: identities(data)[1] for p, data in base17.items()},
                             manifest["base17_files"])
        self.assertEqual(len(manifest["previous_runtime_sets"]), len(sets))
        self.assertEqual(set(by_role["LAUNCHER"]["accepted_installed_filtered"]), set(sets))
        for row in manifest["previous_runtime_sets"]:
            self.assertEqual(row, {"launcher": row["launcher"], **sets[row["launcher"]]})
        for row in manifest["files"]:
            if row["role"] == "DERIVED_BASE_PLUS_12":
                used = {v for pair in sets.values() for v in pair[Path(row["source_path"]).name]}
                if row["raw_git_blob"] in used:
                    self.assertIn(row["raw_git_blob"], row["accepted_installed_old_raw"])
        self.assertIn(by_role["CC_ADMIN"]["raw_git_blob"], by_role["CC_ADMIN"]["restore_history_compatible_raw"])
        self.assertIn(by_role["OPERATOR"]["raw_git_blob"], controller)
        self.assertIn(by_role["CC_CONTROLLER"]["filtered_git_blob"], admin)
        self.assertIn(by_role["CC_EXPORTER"]["filtered_git_blob"], manual)
        self.assertIn(by_role["CC_HISTORY"]["filtered_git_blob"], manual)
        self.assertIn("EXT2 OFF", manifest["safety"]["strategy"])
        self.assertIn("state_restore='FORBIDDEN_AUTOMATICALLY'", installer)
        self.assertIn("PG10_2_DURABLE_STATE_AND_UNKNOWN_INTENTS=UNTOUCHED", installer)
        self.assertIn("PG10_2_REFUSE_DELETE_UNKNOWN_FILE", installer)
        self.assertIn("$pythonCC=Join-Path $cc 'venv\\Scripts\\python.exe'", installer)
        self.assertIn("function started-listener", installer)
        self.assertIn("cc-process ([int]$listener.OwningProcess)", installer)
        self.assertNotIn("Invoke-RestMethod", installer)
        self.assertNotIn("pip install", installer)
        self.assertNotIn("-mode arm", installer)
        self.assertNotIn("Remove-Item", installer)
        check = installer.split("if($mode -eq 'check')", 1)[1].split(
            "need ($env:OS", 1)[0]
        self.assertIn("\x27"+",".join(str(row["order"]) for row in manifest["ordered_patches"])+"\x27) \x27PG10_2_PATCH_ORDER_INVALID\x27", installer)
        self.assertIn("verify-installed $false", check)
        self.assertIn("KNOWN_OLD_OR_NEW", check)
        control = manifest["conversion_control"]
        self.assertNotEqual(control["crlf_raw_git_blob"], control["filtered_git_blob"])
        self.assertNotEqual(control["crlf_raw_sha256"],
                            identities(canonical(ROOT / control["path"]))[0])

    def test_incident_regressions_run_against_derived_worker(self):
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="pg10-3-derived-") as temporary:
            runtime = Path(temporary) / "V20_TradingSystem_M15/v20_runtime"
            runtime.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(ROOT / "V20_TradingSystem_M15/v20_runtime", runtime,
                            dirs_exist_ok=True)
            frozen = ROOT / "V20_TradingSystem_M15/V20-03/offline/stress_v20_03.py"
            frozen_target = Path(temporary) / "V20_TradingSystem_M15/V20-03/offline/stress_v20_03.py"
            frozen_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(frozen, frozen_target)
            shutil.copytree(
                ROOT / "V20_TradingSystem_M15/research_original_v20",
                Path(temporary) / "V20_TradingSystem_M15/research_original_v20",
                dirs_exist_ok=True)
            # Keep the BASE+17 session and recovery expectations on their original worker.
            build_derived(manifest, temporary, patch_count=15)
            recovery_script = "V20_TradingSystem_M15/V20-08/v20-08-protect3-flat-recovery.py"
            target = Path(temporary) / recovery_script
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((ROOT / recovery_script).read_bytes())
            stock_script = "V20_TradingSystem_M15/V20-08/v20-08-live-operator.ps1"
            stock_target = Path(temporary) / stock_script
            stock_target.parent.mkdir(parents=True, exist_ok=True)
            stock_target.write_bytes((ROOT / stock_script).read_bytes())
            env = dict(os.environ)
            env["PYTHONPATH"] = str(temporary) + os.pathsep + str(ROOT)
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            env["V20_DERIVED_INCIDENT_TEST"] = "1"
            result = subprocess.run(
                [sys.executable, "-B", "-m", "unittest",
                 "V20_TradingSystem_M15.v20_runtime.tests.test_finam_live.Incident20261201DerivedWorkerTests",
                 "V20_TradingSystem_M15.v20_runtime.tests.test_finam_live.LiveAdmissionTests.test_20261106_second_position_gets_stop_before_prior_protected_entry_halt",
                 "V20_TradingSystem_M15.v20_runtime.tests.test_pg10_3_flat_recovery",
                 "V20_TradingSystem_M15.v20_runtime.tests.test_r070_overnight_session",
                 "V20_TradingSystem_M15.v20_runtime.tests.test_finam_live.Base15NegativeCashAndProtectedArmTests",
                 "V20_TradingSystem_M15.v20_runtime.tests.test_pg10_4_derived_halt_recovery"],
                cwd=temporary, env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Ran 47 tests", result.stderr)

            # A fresh interpreter isolates journal doubles used by the legacy tests.
            build_derived(manifest, temporary)
            # Windows runners may expose RUNNER~1. Supply canonical paths to the
            # fixtures so the real journal and approval path checks stay intact.
            env["TMPDIR"] = str(Path(temporary).resolve().parent)
            prefix = "V20_TradingSystem_M15.v20_runtime.tests."
            for tests, expected in (
                (["test_pg10_8_protect3_reset"], 17),
                (["test_finam_live.Incident20261201DerivedWorkerTests",
                  "test_finam_live.Base15NegativeCashAndProtectedArmTests",
                  "test_r070_v20_protection_handoff.R070V20HandoffTests."
                  "test_protect3_readonly_handoff_from_original_seal_to_m15_and_quote"], 22),
            ):
                result = subprocess.run(
                    [sys.executable, "-B", "-m", "unittest", *(prefix + x for x in tests)],
                    cwd=temporary, env=env, capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(f"Ran {expected} tests", result.stderr)
                self.assertNotIn("skipped=", result.stderr)

    def test_windows_functional_install_recovery_and_cc_restart(self):
        if os.name != "nt":
            self.skipTest("native Windows synthetic installer functions")
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="pg10-2-functional-") as temporary:
            root = Path(temporary)
            build = root / "build"
            package = root / "package"
            derived = build_derived(manifest, build)
            for row in manifest["files"]:
                data = derived[row["package_path"]] if row["package_path"] in derived else canonical(ROOT / row["package_path"])
                path = package / row["package_path"]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            path = package / MANIFEST_PATH.name
            path.write_bytes(canonical(MANIFEST_PATH))
            harness = r'''
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$source=Get-Content -LiteralPath $env:PG_INSTALLER -Raw -Encoding UTF8
$cut=[regex]::Match($source,'(?m)^verify-package\r?$')
if(-not $cut.Success){throw 'FUNCTION_TOP_LEVEL_BOUNDARY_MISSING'}
$source=$source.Substring(0,$cut.Index)
$v20=Join-Path $env:PG_ROOT 'V20Lab'
$cc=Join-Path $env:PG_ROOT 'Control Center'
$panel=Join-Path $cc 'v20-preview-d80f2446'
$stage=Join-Path $v20 'pretrade-08\live-08'
$runtime=Join-Path $v20 'pretrade-08\live-runtime-08\V20_TradingSystem_M15\v20_runtime'
$pythonCC=Join-Path $cc 'venv\Scripts\python.exe'
$pythonBaseCC=Join-Path $cc 'runtime\python312\python.exe'
$robots=@('v20-shallow','v20-obv','v20-inside')
$PackageRoot=$env:PG_PACKAGE
$BackupRoot=$env:PG_BACKUP
$manifestPath=Join-Path $PackageRoot 'pg10-2-release-manifest.json'
$release=Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8|ConvertFrom-Json
$releaseSha=$null
$RecoveryPhrase=''
$ccMutex=$null
$ccMutexHeld=$false
$definitions=[regex]::Matches($source,'(?ms)^function\s+.*?(?=^function\s+|\z)')
foreach($definition in $definitions){Invoke-Expression $definition.Value}
$releaseSha=sha256 ([IO.File]::ReadAllBytes($manifestPath))
$RecoveryPhrase=''
$ccMutex=$null
$ccMutexHeld=$false
$items=@($release.files|Where-Object {$_.install -ne 'none'})
foreach($item in $items){
 $path=target ([string]$item.install) ([string]$item.source_path)
 [IO.Directory]::CreateDirectory((Split-Path $path -Parent))|Out-Null
 [IO.File]::WriteAllBytes($path,[Text.Encoding]::UTF8.GetBytes('old-known-byte-content '+$item.source_path))
}
[IO.Directory]::CreateDirectory((Split-Path $pythonCC -Parent))|Out-Null
[IO.File]::WriteAllBytes($pythonCC,[Text.Encoding]::ASCII.GetBytes('synthetic-python'))
backup-targets $BackupRoot $true
$backup=backup-verify $BackupRoot
$tx=[ordered]@{schema='pg10.2.install-transaction.v1';id='0123456789abcdef0123456789abcdef';release_sha256=$releaseSha;backup_sha256=sha256 ([IO.File]::ReadAllBytes((Join-Path $BackupRoot 'backup.json')));status='PREPARED';coherent_before=$true;cc_was_running=$true;last_write_id='';created_utc=[datetimeoffset]::UtcNow.ToString('o');updated_utc=[datetimeoffset]::UtcNow.ToString('o')}
write-json (transaction-path) $tx $false
$tx=transaction-read
$script:flatCalls=0
function broker-flat([string]$path){$script:flatCalls++}
broker-flat-for-state 'NEW' $tx.id
need ($script:flatCalls -eq 1) 'COHERENT_FLAT_PATH_NOT_USED'
$refused=$false
try{broker-flat-for-state 'MIXED' $tx.id}catch{$refused=$_.Exception.Message -ceq 'PG10_2_MIXED_RUNTIME_REQUIRES_EXTERNAL_FINAM_READONLY_FLAT'}
need ($refused -and $script:flatCalls -eq 1) 'MIXED_FLAT_GATE_BYPASSED'
$RecoveryPhrase='PG10_2_EXTERNAL_FINAM_READONLY_FLAT_CONFIRMED '+$tx.id
broker-flat-for-state 'MIXED' $tx.id
need ($script:flatCalls -eq 1) 'MIXED_EXTERNAL_FLAT_NOT_SEPARATE'
for($i=0;$i -lt 3;$i++){install-file $items[$i] $tx}
transaction-write $tx 'INTERRUPTED'
assert-targets-known $backup
$unknownItem=$items[4]
$unknownPath=target ([string]$unknownItem.install) ([string]$unknownItem.source_path)
$knownNew=[IO.File]::ReadAllBytes((Join-Path $PackageRoot ([string]$unknownItem.package_path).Replace('/','\')))
[IO.File]::WriteAllBytes($unknownPath,[Text.Encoding]::UTF8.GetBytes('unknown-not-old-or-new'))
$rejected=$false
try{assert-targets-known $backup}catch{$rejected=$_.Exception.Message -match 'PG10_2_UNKNOWN_TARGET_BYTES_'}
need ($rejected) 'UNKNOWN_BYTES_ACCEPTED'
need (([Text.Encoding]::UTF8.GetString([IO.File]::ReadAllBytes($unknownPath))) -ceq 'unknown-not-old-or-new') 'UNKNOWN_BYTES_OVERWRITTEN'
[IO.File]::WriteAllBytes($unknownPath,$knownNew)
restore-targets $BackupRoot $backup
verify-backup-installed $backup
transaction-write $tx 'RECOVERED'
need ((transaction-read).status -ceq 'RECOVERED') 'RECOVERY_STATE_NOT_DURABLE'
Write-Output 'PG10_2_FUNCTIONAL_INTERRUPTED_RECOVERY=PASS_ATOMIC_KNOWN_BYTES_ONLY'
$script:listenerUp=$true
$script:listenerPid=1001
$script:healthOk=$false
function cc-listener{
 if($script:listenerUp){return [pscustomobject]@{OwningProcess=$script:listenerPid}}
 return $null
}
function Get-CimInstance{
 param($ClassName,$Filter)
 return [pscustomobject]@{ProcessId=$script:listenerPid;ExecutablePath=$pythonCC;CommandLine='python -I -B -m streamlit run v20_app.py --server.port=8502'}
}
function Stop-Process{param($Id,$ErrorAction);need ($Id -eq $script:listenerPid) 'WRONG_CC_PID_STOPPED';$script:listenerUp=$false}
function Start-Process{
 param($FilePath,$ArgumentList,$WorkingDirectory,$WindowStyle,$RedirectStandardOutput,$RedirectStandardError,[switch]$PassThru)
 $script:listenerPid=2001;$script:listenerUp=$true
 return [pscustomobject]@{Id=2001;HasExited=$false}
}
function Invoke-WebRequest{
 param($Uri,[switch]$UseBasicParsing,$TimeoutSec)
 $content=if($script:healthOk){'ok'}else{'not-ready'}
 return [pscustomobject]@{StatusCode=200;Content=$content}
}
need ((cc-running) -eq 1001) 'CC_EXISTING_PROCESS_NOT_RECOGNIZED'
need (stop-cc) 'CC_WAS_RUNNING_NOT_RECORDED'
need ($null -eq (cc-listener)) 'CC_LISTENER_NOT_STOPPED'
$healthRefused=$false
try{start-cc $false $backup $tx}catch{$healthRefused=$true}
need ($healthRefused) 'CC_FALSE_RUNNING_PASS_ACCEPTED'
$script:listenerUp=$false
$script:healthOk=$true
$ccOutput=@(start-cc $false $backup $tx) -join '|'
need ($ccOutput -match 'PG10_2_CC_RUNNING=PASS_NEW_PROCESS_LOOPBACK_HEALTH_AND_BACKUP_SOURCE_IDS') 'CC_VERIFIED_RESTART_MISSING'
need ((cc-running) -eq 2001) 'CC_NEW_PROCESS_NOT_OBSERVED'
Write-Output 'PG10_2_FUNCTIONAL_CC_RESTART=PASS_PROCESS_LISTENER_HEALTH_IDS_NO_COMMANDS'
$script:listenerUp=$true
$script:listenerPid=3002
$script:launcherPid=3001
function Get-CimInstance{
 param($ClassName,$Filter)
 $id=[int]([regex]::Match($Filter,'ProcessId=(\d+)').Groups[1].Value)
 if($id -eq $script:listenerPid){return [pscustomobject]@{ProcessId=$id;ParentProcessId=$script:launcherPid;ExecutablePath=$pythonBaseCC;CommandLine='python -I -B -m streamlit run v20_app.py --server.port=8502'}}
 if($id -eq $script:launcherPid){return [pscustomobject]@{ProcessId=$id;ParentProcessId=0;ExecutablePath=$pythonCC;CommandLine='python -I -B -m streamlit run v20_app.py --server.port=8502'}}
 return $null
}
need ((cc-running) -eq 3002) 'CC_OLD_BASE_OR_NEW_VENV_CHILD_NOT_RECOGNIZED'
$childListener=[pscustomobject]@{OwningProcess=3002}
need (started-listener $childListener ([pscustomobject]@{Id=3001})) 'CC_VENV_DIRECT_CHILD_REJECTED'
need (-not (started-listener $childListener ([pscustomobject]@{Id=9999}))) 'CC_UNRELATED_LISTENER_ACCEPTED'
$script:listenerUp=$false
function Start-Process{
 param($FilePath,$ArgumentList,$WorkingDirectory,$WindowStyle,$RedirectStandardOutput,$RedirectStandardError,[switch]$PassThru)
 $script:launcherPid=4001;$script:listenerPid=4002;$script:listenerUp=$true
 return [pscustomobject]@{Id=4001;HasExited=$false}
}
$ccOutput=@(start-cc $false $backup $tx) -join '|'
need ($ccOutput -match 'PG10_2_CC_RUNNING=PASS_NEW_PROCESS_LOOPBACK_HEALTH_AND_BACKUP_SOURCE_IDS') 'CC_VENV_CHILD_RESTART_FAILED'
need ((cc-running) -eq 4002) 'CC_VENV_CHILD_RUNTIME_NOT_OBSERVED'
Write-Output 'PG10_2_FUNCTIONAL_VENV_PROCESS_TREE=PASS_OLD_BASE_AND_NEW_DIRECT_CHILD'
'''
            script = root / "functional-install.ps1"
            script.write_text(harness, encoding="utf-8-sig")
            environment = os.environ.copy()
            environment.update(PG_ROOT=str(root / "runtime"),
                               PG_INSTALLER=str(RELEASE / "pg10-2-all3-cc-install.ps1"),
                               PG_PACKAGE=str(package), PG_BACKUP=str(root / "recovery"))
            result = subprocess.run(
                ["powershell.exe", "-noprofile", "-noninteractive",
                 "-executionpolicy", "bypass", "-file", str(script)],
                cwd=root, env=environment, capture_output=True, text=True,
                timeout=45, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            for marker in ("PG10_2_FUNCTIONAL_INTERRUPTED_RECOVERY=PASS",
                           "PG10_2_FUNCTIONAL_CC_RESTART=PASS",
                           "PG10_2_FUNCTIONAL_VENV_PROCESS_TREE=PASS"):
                self.assertIn(marker, result.stdout)

    def test_windows_full_forward_recovery_stable_transaction(self):
        if os.name != "nt":
            self.skipTest("native Windows full installer scenario")
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="pg10-2-full-install-") as temporary:
            root = Path(temporary)
            package = root / "package"
            materialize_package(manifest, package, root / "build")
            old = historical_installed_bytes(manifest, root / "old-build")
            old_targets = root / "old-targets"
            for row in manifest["files"]:
                if row["source_path"] not in old:
                    continue
                data = old[row["source_path"]]
                if row["source_path"].endswith("/finam_live.py"):
                    data = data.replace(b"\n", b"\r\n")
                path = old_targets / row["source_path"]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            self.assertEqual(
                raw_git_blob(old_targets / "V20_TradingSystem_M15/v20_runtime/finam_live.py", root),
                "1eeb71cfaf81a56e65062a375ed9362fd805512a")
            installer_text = MANIFEST_PATH.with_name("pg10-2-all3-cc-install.ps1").read_text(encoding="utf-8")
            installer_text = installer_text.replace("C:\\V20Lab", "@V20@").replace("C:\\Control Center", "@CC@")
            installer_text = installer_text.replace("@V20@", str(root / "V20Lab")).replace("@CC@", str(root / "Control Center"))
            python_gate = "$pythonCC=Join-Path $cc 'venv\\Scripts\\python.exe'"
            self.assertIn(python_gate, installer_text)
            installer_text = installer_text.replace(python_gate, "$pythonCC=$env:PG_PYTHON", 1)
            self.assertNotIn("C:\\V20Lab", installer_text)
            self.assertNotIn("C:\\Control Center", installer_text)
            admin_gate = "need ($identity.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) 'PG10_2_ADMIN_REQUIRED'"
            self.assertIn(admin_gate, installer_text)
            installer_text = installer_text.replace(
                admin_gate, "need ($env:PG_SYNTHETIC_ADMIN -ceq '1') 'PG10_2_ADMIN_REQUIRED'", 1)
            installer = root / "full-installer.ps1"
            installer.write_text(installer_text, encoding="utf-8-sig")
            harness = r'''
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
function need([bool]$ok,[string]$code){if(-not $ok){throw $code}}
$env:COMPUTERNAME='URIU-PC'
$env:OS='Windows_NT'
$script:tasks=@{}
foreach($name in @('v20-shallow','v20-obv','v20-inside')){$script:tasks[$name]='Running'}
$script:listenerUp=$true
$script:listenerPid=1001
$script:pythonCC=$env:PG_PYTHON
$script:brokerCalls=0
$script:backupCalls=0
$script:forbiddenCalls=0
function Get-ScheduledTask{param($TaskName,$TaskPath,$ErrorAction);return [pscustomobject]@{State=$script:tasks[$TaskName]}}
function Stop-ScheduledTask{
 param($TaskName,$TaskPath,$ErrorAction)
 if($env:PG_INJECT_PENDING -eq '1' -and -not $script:pendingInjected){
  $script:pendingInjected=$true
  $id='00000000000000000000000000000004'
  $request='{"schema":"cc.v20.command-journal.v1","request_id":"'+$id+'","utc":"2026-12-03T00:00:00+00:00","phase":"prepared","robot":"v20-shallow","action":"pause"}'+"`n"
  $release='{"schema":"cc.v20.release.v1","approved":true,"robot":"v20-shallow","action":"pause","request_id":"'+$id+'","actor_sid":"S-1-5-18","issued_utc":"2026-12-03T00:00:00+00:00","expires_utc":"2026-12-03T00:01:30+00:00"}'+"`n"
  [IO.Directory]::CreateDirectory((Join-Path $env:PG_ROOT 'Control Center\data\private\cc07-requests'))|Out-Null
  [IO.File]::WriteAllText((Join-Path $env:PG_ROOT ('Control Center\data\private\cc07-requests\'+$id+'.jsonl')),$request,[Text.UTF8Encoding]::new($false))
  [IO.File]::WriteAllText((Join-Path $env:PG_ROOT 'Control Center\data\private\cc07-v20-release.json'),$release,[Text.UTF8Encoding]::new($false))
 }
 $script:tasks[$TaskName]='Ready'
}
function Start-ScheduledTask{
 param($TaskName,$TaskPath,$ErrorAction)
 $script:tasks[$TaskName]='Running'
 $slug=$TaskName.Substring(4)
 $log=Join-Path $env:PG_ROOT ('V20Lab\robots\'+$slug+'\logs\live-m15.jsonl')
 [IO.Directory]::CreateDirectory((Split-Path $log -Parent))|Out-Null
 $row=@{utc=[datetimeoffset]::UtcNow.ToString('o');robot=$TaskName;state='HALTED_NO_NEW_ENTRIES'}|ConvertTo-Json -Compress
 [IO.File]::AppendAllText($log,$row+[Environment]::NewLine,[Text.UTF8Encoding]::new($false))
}
function Start-Sleep{param($Seconds)}
function powershell.exe{
 $joined=$args -join ' '
 $global:LASTEXITCODE=0
 if($joined -match ' -mode (arm|halt)( |$)'){$script:forbiddenCalls++;throw 'ARM_HALT_FORBIDDEN'}
 if($joined -match ' -mode backup( |$)'){
  $script:backupCalls++
  Write-Output 'v20_08_5_backup=PASS'
  return
 }
 if($joined -match ' -mode readonly( |$)'){
  $script:brokerCalls++
  Write-Output 'v20_08_4_positions=0'
  Write-Output 'v20_08_4_active_orders=0'
  Write-Output 'v20_08_4_order_posts=zero'
  return
 }
 if($joined -match ' -mode verify( |$)'){return}
 throw ('UNEXPECTED_POWERSHELL_CALL '+$joined)
}
function Get-CimInstance{
 param($ClassName,$Filter)
 return [pscustomobject]@{ProcessId=$script:listenerPid;ParentProcessId=0;ExecutablePath=$script:pythonCC;CommandLine='python -I -B -m streamlit run v20_app.py --server.port=8502'}
}
function Get-NetTCPConnection{
 param($LocalAddress,$LocalPort,$State,$ErrorAction)
 if($script:listenerUp){return [pscustomobject]@{OwningProcess=$script:listenerPid}}
 return $null
}
function Stop-Process{param($Id,$ErrorAction);need ($Id -eq $script:listenerPid) 'WRONG_CC_PID';$script:listenerUp=$false}
function Start-Process{
 param($FilePath,$ArgumentList,$WorkingDirectory,$WindowStyle,$RedirectStandardOutput,$RedirectStandardError,[switch]$PassThru)
 $script:listenerPid=2001;$script:listenerUp=$true
 return [pscustomobject]@{Id=2001;HasExited=$false}
}
function Invoke-WebRequest{param($Uri,[switch]$UseBasicParsing,$TimeoutSec);return [pscustomobject]@{StatusCode=200;Content='ok'}}
$root=$env:PG_ROOT
$v20=Join-Path $root 'V20Lab'
$cc=Join-Path $root 'Control Center'
$stage=Join-Path $v20 'pretrade-08\live-08'
$runtime=Join-Path $v20 'pretrade-08\live-runtime-08\V20_TradingSystem_M15\v20_runtime'
$panel=Join-Path $cc 'v20-preview-d80f2446'
function target([string]$kind,[string]$sourcePath){
 $name=Split-Path $sourcePath -Leaf
 if($kind -eq 'v20_runtime'){return Join-Path $runtime $name}
 if($kind -eq 'v20_stage'){return Join-Path $stage $name}
 if($kind -eq 'cc_panel'){return Join-Path $panel ($sourcePath.Substring('ControlCenter/'.Length).Replace('/','\'))}
 if($kind -eq 'cc_controller'){return Join-Path $cc 'cc07-operator\cc07-v20-operator.ps1'}
 if($kind -eq 'none'){return ''}
 throw 'PG10_2_INSTALL_TARGET_INVALID'
}
$manifest=Get-Content -LiteralPath (Join-Path $env:PG_PACKAGE 'pg10-2-release-manifest.json') -Raw|ConvertFrom-Json
$items=@($manifest.files|Where-Object {$_.install -ne 'none'})
foreach($item in $items){
 if($item.allow_absent -eq $true){continue}
 $path=target ([string]$item.install) ([string]$item.source_path)
 [IO.Directory]::CreateDirectory((Split-Path $path -Parent))|Out-Null
 $old=Join-Path $env:PG_OLD_TARGETS ([string]$item.source_path).Replace('/','\')
 [IO.File]::WriteAllBytes($path,[IO.File]::ReadAllBytes($old))
}
foreach($name in @('v20-shallow','v20-obv','v20-inside')){
 $switch=Join-Path $v20 ('robots\'+$name.Substring(4)+'\safety\stage8-trading-kill-switch.json')
 [IO.Directory]::CreateDirectory((Split-Path $switch -Parent))|Out-Null
 [IO.File]::WriteAllText($switch,'{"state":"HALTED"}',[Text.UTF8Encoding]::new($false))
}
[IO.Directory]::CreateDirectory((Join-Path $cc 'venv\Scripts'))|Out-Null
[IO.File]::WriteAllText((Join-Path $cc 'venv\Scripts\python.exe'),'synthetic-runtime',[Text.UTF8Encoding]::new($false))
$durable=@{}
foreach($path in @(
 (Join-Path $v20 'robots\shallow\state\v20-real-intents.sqlite3'),
 (Join-Path $cc 'data\private\cc07-requests\original-request.jsonl'),
 (Join-Path $cc 'data\private\cc07-release-history\original-release.json'),
 (Join-Path $cc 'data\control-audit\v20-control.jsonl'))){
 [IO.Directory]::CreateDirectory((Split-Path $path -Parent))|Out-Null
 [IO.File]::WriteAllText($path,'durable-original',[Text.UTF8Encoding]::new($false))
 $durable[$path]=[IO.File]::ReadAllBytes($path)
}
$backup=Join-Path $root 'transaction'
$third=Join-Path $stage 'v20-08-live-launch.ps1'
$lock=$null
$firstError=''
try{
 [IO.File]::SetAttributes($third,[IO.FileAttributes]::ReadOnly)
 $failed=$false
 try{& $env:PG_FULL_INSTALLER -mode install -PackageRoot $env:PG_PACKAGE -BackupRoot $backup}catch{$failed=$true;$firstError=$_.Exception.Message}
 need $failed 'INITIAL_INTERRUPTION_NOT_REACHED'
}finally{[IO.File]::SetAttributes($third,[IO.FileAttributes]::Normal)}
Write-Output ('PG10_2_2_FIRST_ATTEMPT_ERROR='+$firstError)
$tx=Get-Content -LiteralPath (Join-Path $backup 'transaction.json') -Raw|ConvertFrom-Json
$stable=$tx.id
need ($tx.status -ceq 'INTERRUPTED') 'FIRST_INTERRUPTION_NOT_DURABLE'
need ($script:listenerUp -eq $false) 'CC_NOT_QUIESCENT_AFTER_INTERRUPTION'
need (@($script:tasks.Values|Where-Object {$_ -eq 'Ready'}).Count -eq 3) 'WORKERS_NOT_QUIESCENT_AFTER_INTERRUPTION'
$failed=$false
try{& $env:PG_FULL_INSTALLER -mode install -PackageRoot $env:PG_PACKAGE -BackupRoot $backup}catch{$failed=$true}
need $failed 'MIXED_WITHOUT_PHRASE_ACCEPTED'
$tx2=Get-Content -LiteralPath (Join-Path $backup 'transaction.json') -Raw|ConvertFrom-Json
need ($tx2.id -ceq $stable) 'TRANSACTION_ID_CHANGED'
need ($tx2.status -ceq 'INTERRUPTED') 'REFUSAL_NOT_PRESERVED'
$phrase='PG10_2_EXTERNAL_FINAM_READONLY_FLAT_CONFIRMED '+$stable
& $env:PG_FULL_INSTALLER -mode install -PackageRoot $env:PG_PACKAGE -BackupRoot $backup -RecoveryPhrase $phrase
$tx3=Get-Content -LiteralPath (Join-Path $backup 'transaction.json') -Raw|ConvertFrom-Json
need ($tx3.id -ceq $stable -and $tx3.status -ceq 'COMPLETED') 'FORWARD_RECOVERY_NOT_COMPLETED'
need ($tx3.cc_was_running -eq $true) 'ORIGINAL_CC_STATE_LOST'
need ($script:listenerUp -and $script:listenerPid -eq 2001) 'CC_NOT_RESTORED'
need (@($script:tasks.Values|Where-Object {$_ -eq 'Running'}).Count -eq 3) 'WORKERS_NOT_RUNNING_HALTED'
Write-Output 'PG10_2_2_FULL_MIXED_RESUME=PASS_STABLE_TRANSACTION_AND_CC_RESTORED'
$lock=$null
try{
 [IO.File]::SetAttributes($third,[IO.FileAttributes]::ReadOnly)
 $failed=$false
 try{& $env:PG_FULL_INSTALLER -mode install -PackageRoot $env:PG_PACKAGE -BackupRoot $backup -RecoveryPhrase $phrase}catch{$failed=$true}
 need $failed 'REPEATED_INTERRUPTION_NOT_REACHED'
}finally{[IO.File]::SetAttributes($third,[IO.FileAttributes]::Normal)}
$tx4=Get-Content -LiteralPath (Join-Path $backup 'transaction.json') -Raw|ConvertFrom-Json
need ($tx4.id -ceq $stable -and $tx4.status -ceq 'INTERRUPTED') 'REPEATED_INTERRUPTION_NOT_DURABLE'
& $env:PG_FULL_INSTALLER -mode install -PackageRoot $env:PG_PACKAGE -BackupRoot $backup -RecoveryPhrase $phrase
$tx5=Get-Content -LiteralPath (Join-Path $backup 'transaction.json') -Raw|ConvertFrom-Json
need ($tx5.id -ceq $stable -and $tx5.status -ceq 'COMPLETED') 'SECOND_RECOVERY_FAILED'
foreach($path in $durable.Keys){need (([Convert]::ToBase64String([IO.File]::ReadAllBytes($path))) -ceq [Convert]::ToBase64String($durable[$path])) ('DURABLE_DATA_CHANGED_'+$path)}
need ($script:forbiddenCalls -eq 0) 'ARM_OR_HALT_OBSERVED'
need ($script:backupCalls -eq 1) 'BACKUP_REWRITTEN_ON_RESUME'
Write-Output 'PG10_2_2_REPEATED_RECOVERY=PASS_DURABLE_DATA_PRESERVED_NO_AUTO_ARM'
'''
            script = root / "full-forward.ps1"
            harness = harness.replace("$script:", "$global:")
            script.write_text(harness, encoding="utf-8-sig")
            environment = os.environ.copy()
            environment.update(PG_ROOT=str(root), PG_PACKAGE=str(package),
                               PG_FULL_INSTALLER=str(installer),
                               PG_OLD_TARGETS=str(old_targets), PG_SYNTHETIC_ADMIN="1",
                               PG_PYTHON=sys.executable)
            result = subprocess.run(
                ["powershell.exe", "-noprofile", "-noninteractive",
                 "-executionpolicy", "bypass", "-file", str(script)],
                cwd=root, env=environment, capture_output=True, text=True,
                timeout=60, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("PG10_2_2_FULL_MIXED_RESUME=PASS", result.stdout)
            self.assertIn("PG10_2_2_REPEATED_RECOVERY=PASS", result.stdout)

    def test_windows_base12_shared_install_rollback_recover(self):
        if os.name != "nt":
            self.skipTest("native Windows full installer BASE+12 shared identity scenario")
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="pg10-2-base12-shared-") as temporary:
            root = Path(temporary)
            package = root / "package"
            materialize_package(manifest, package, root / "build")
            old = base12_installed_bytes(manifest, root / "old-build")
            for source, data in base17_bytes(manifest, root / "build17").items():
                fixture = root / "base17" / source
                fixture.parent.mkdir(parents=True, exist_ok=True)
                fixture.write_bytes(data)
            launcher16, modules16 = previous_runtime(manifest, root / "build16", 14, True)
            self.assertEqual(identities(launcher16)[1], "39ce25658c39eb017a4ffdca1fcd304f3609a592")
            (root / "launcher16.ps1").write_bytes(launcher16)
            for path, data in modules16.items():
                (root / Path(path).name).write_bytes(data)
            old_targets = root / "old-targets"
            for source, data in old.items():
                path = old_targets / source
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            historical_targets = root / "historical-targets"
            historical_sources = {
                "ControlCenter/v20_admin_control.py": "ef2fa2cd6b0ddfefc920548995274f123c5884bf",
                "ControlCenter/deployment/v20_live_export.py": "969d9cef2832b5b8ec243ef275de5e63c4e820a2",
            }
            for source, identity in historical_sources.items():
                path = historical_targets / source
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(historical_cc_bytes(identity))
            current_targets = root / "current-targets"
            for source, data in previous_complete_installed_bytes(manifest, root / "current-build").items():
                path = current_targets / source
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            from ControlCenter.deployment.v20_jsonl_history import archives, rotate
            private = root / "Control Center/data/private"
            requests = private / "cc07-requests"
            releases = private / "cc07-release-history"
            requests.mkdir(parents=True)
            releases.mkdir(parents=True)
            request_id = "a" * 32
            events = (
                {"schema": "cc.v20.command-journal.v1", "request_id": request_id,
                 "utc": "2026-12-01T00:00:00+00:00", "phase": "prepared",
                 "robot": "v20-shallow", "action": "pause"},
                {"schema": "cc.v20.command-journal.v1", "request_id": request_id,
                 "utc": "2026-12-01T00:00:01+00:00", "phase": "finished",
                 "decision": "EXECUTED"},
            )
            (requests / (request_id + ".jsonl")).write_text(
                "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in events),
                encoding="ascii")
            release_id = "d" * 32
            release = {"schema": "cc.v20.release.v1", "approved": True,
                       "robot": "v20-shallow", "action": "pause", "request_id": release_id,
                       "actor_sid": "S-1-5-18", "issued_utc": "2026-12-01T00:00:00+00:00",
                       "expires_utc": "2026-12-01T00:01:30+00:00"}
            (releases / (release_id + ".json")).write_text(
                json.dumps(release, separators=(",", ":")) + "\n", encoding="ascii")
            audit = root / "Control Center/data/control-audit/v20-control.jsonl"
            audit.parent.mkdir(parents=True)
            audit_row = {"schema": "cc.v20.audit.v1", "utc": "2026-12-01T00:00:00+00:00",
                         "request_id": request_id, "robot": "v20-shallow", "action": "pause",
                         "actor_sid": "S-1-5-18", "phase": "finished", "result": "verified_pause"}
            audit.write_text(json.dumps(audit_row, separators=(",", ":")) + "\n", encoding="ascii")
            rotate(audit)
            self.assertEqual(len(archives(audit, "v20-control", verify=True)), 1)
            for robot in ("shallow", "obv", "inside"):
                state = root / "V20Lab/robots" / robot / "state/v20-real-intents.sqlite3"
                state.parent.mkdir(parents=True, exist_ok=True)
                state.write_bytes(b"synthetic durable SQLite\x00" + robot.encode("ascii"))
                active = state.parent.parent / "logs/live-m15.jsonl"
                active.parent.mkdir(parents=True, exist_ok=True)
                row = {"robot": "v20-" + robot, "state": "HALTED_NO_NEW_ENTRIES",
                       "utc": "2026-12-01T00:00:00+00:00"}
                active.write_text(json.dumps(row, separators=(",", ":")) + "\n", encoding="ascii")
                rotate(active, robot="v20-" + robot)
                self.assertEqual(len(archives(active, "live-m15", verify=True)), 1)
            installer_text = MANIFEST_PATH.with_name("pg10-2-all3-cc-install.ps1").read_text(encoding="utf-8")
            installer_text = installer_text.replace("C:\\V20Lab", "@V20@").replace("C:\\Control Center", "@CC@")
            installer_text = installer_text.replace("@V20@", str(root / "V20Lab")).replace("@CC@", str(root / "Control Center"))
            python_gate = "$pythonCC=Join-Path $cc 'venv\\Scripts\\python.exe'"
            self.assertIn(python_gate, installer_text)
            installer_text = installer_text.replace(python_gate, "$pythonCC=$env:PG_PYTHON", 1)
            admin_gate = "need ($identity.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) 'PG10_2_ADMIN_REQUIRED'"
            installer_text = installer_text.replace(
                admin_gate, "need ($env:PG_SYNTHETIC_ADMIN -ceq '1') 'PG10_2_ADMIN_REQUIRED'", 1)
            restore_gate = "    restore-targets $BackupRoot $backup"
            self.assertIn(restore_gate, installer_text)
            installer_text = installer_text.replace(
                restore_gate, "    $global:restoreCalls++\n    restore-targets $BackupRoot $backup", 1)
            installer = root / "full-installer.ps1"
            installer.write_text(installer_text, encoding="utf-8-sig")
            harness = r'''
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
function need([bool]$ok,[string]$code){if(-not $ok){throw $code}}
$env:COMPUTERNAME='URIU-PC'
$env:OS='Windows_NT'
$script:tasks=@{}
foreach($name in @('v20-shallow','v20-obv','v20-inside')){$script:tasks[$name]='Running'}
$script:listenerUp=$true
$script:listenerPid=1001
$script:pythonCC=$env:PG_PYTHON
$script:restoreCalls=0
$script:pendingInjected=$false
$script:brokerCalls=0
$script:backupCalls=0
$script:forbiddenCalls=0
function Get-ScheduledTask{param($TaskName,$TaskPath,$ErrorAction);return [pscustomobject]@{State=$script:tasks[$TaskName]}}
function Stop-ScheduledTask{
 param($TaskName,$TaskPath,$ErrorAction)
 if($env:PG_INJECT_PENDING -eq '1' -and -not $script:pendingInjected){
  $script:pendingInjected=$true
  $id='00000000000000000000000000000004'
  $request='{"schema":"cc.v20.command-journal.v1","request_id":"'+$id+'","utc":"2026-12-03T00:00:00+00:00","phase":"prepared","robot":"v20-shallow","action":"pause"}'+"`n"
  $release='{"schema":"cc.v20.release.v1","approved":true,"robot":"v20-shallow","action":"pause","request_id":"'+$id+'","actor_sid":"S-1-5-18","issued_utc":"2026-12-03T00:00:00+00:00","expires_utc":"2026-12-03T00:01:30+00:00"}'+"`n"
  [IO.Directory]::CreateDirectory((Join-Path $env:PG_ROOT 'Control Center\data\private\cc07-requests'))|Out-Null
  [IO.File]::WriteAllText((Join-Path $env:PG_ROOT ('Control Center\data\private\cc07-requests\'+$id+'.jsonl')),$request,[Text.UTF8Encoding]::new($false))
  [IO.File]::WriteAllText((Join-Path $env:PG_ROOT 'Control Center\data\private\cc07-v20-release.json'),$release,[Text.UTF8Encoding]::new($false))
 }
 $script:tasks[$TaskName]='Ready'
}
function Start-ScheduledTask{
 param($TaskName,$TaskPath,$ErrorAction)
 $script:tasks[$TaskName]='Running'
 $slug=$TaskName.Substring(4)
 $log=Join-Path $env:PG_ROOT ('V20Lab\robots\'+$slug+'\logs\live-m15.jsonl')
 [IO.Directory]::CreateDirectory((Split-Path $log -Parent))|Out-Null
 $row=@{utc=[datetimeoffset]::UtcNow.ToString('o');robot=$TaskName;state='HALTED_NO_NEW_ENTRIES'}|ConvertTo-Json -Compress
 [IO.File]::AppendAllText($log,$row+[Environment]::NewLine,[Text.UTF8Encoding]::new($false))
}
function Start-Sleep{param($Seconds)}
function powershell.exe{
 $joined=$args -join ' '
 $global:LASTEXITCODE=0
 if($joined -match ' -mode (arm|halt)( |$)'){$script:forbiddenCalls++;throw 'ARM_HALT_FORBIDDEN'}
 if($joined -match ' -mode backup( |$)'){$script:backupCalls++;Write-Output 'v20_08_5_backup=PASS';return}
 if($joined -match ' -mode readonly( |$)'){
  $script:brokerCalls++
  Write-Output 'v20_08_4_positions=0'
  Write-Output 'v20_08_4_active_orders=0'
  Write-Output 'v20_08_4_order_posts=zero'
  return
 }
 if($joined -match ' -mode verify( |$)'){return}
 throw ('UNEXPECTED_POWERSHELL_CALL '+$joined)
}
function Get-CimInstance{
 param($ClassName,$Filter)
 return [pscustomobject]@{ProcessId=$script:listenerPid;ParentProcessId=0;ExecutablePath=$script:pythonCC;CommandLine='python -I -B -m streamlit run v20_app.py --server.port=8502'}
}
function Get-NetTCPConnection{
 param($LocalAddress,$LocalPort,$State,$ErrorAction)
 if($script:listenerUp){return [pscustomobject]@{OwningProcess=$script:listenerPid}}
 return $null
}
function Stop-Process{param($Id,$ErrorAction);need ($Id -eq $script:listenerPid) 'WRONG_CC_PID';$script:listenerUp=$false}
function Start-Process{
 param($FilePath,$ArgumentList,$WorkingDirectory,$WindowStyle,$RedirectStandardOutput,$RedirectStandardError,[switch]$PassThru)
 $script:listenerPid=2001;$script:listenerUp=$true
 return [pscustomobject]@{Id=2001;HasExited=$false}
}
function Invoke-WebRequest{param($Uri,[switch]$UseBasicParsing,$TimeoutSec);return [pscustomobject]@{StatusCode=200;Content='ok'}}
$root=$env:PG_ROOT
$v20=Join-Path $root 'V20Lab'
$cc=Join-Path $root 'Control Center'
$stage=Join-Path $v20 'pretrade-08\live-08'
$runtime=Join-Path $v20 'pretrade-08\live-runtime-08\V20_TradingSystem_M15\v20_runtime'
$panel=Join-Path $cc 'v20-preview-d80f2446'
function target([string]$kind,[string]$sourcePath){
 $name=Split-Path $sourcePath -Leaf
 if($kind -eq 'v20_runtime'){return Join-Path $runtime $name}
 if($kind -eq 'v20_stage'){return Join-Path $stage $name}
 if($kind -eq 'cc_panel'){return Join-Path $panel ($sourcePath.Substring('ControlCenter/'.Length).Replace('/','\'))}
 if($kind -eq 'cc_controller'){return Join-Path $cc 'cc07-operator\cc07-v20-operator.ps1'}
 if($kind -eq 'none'){return ''}
 throw 'PG10_2_INSTALL_TARGET_INVALID'
}
$manifest=Get-Content -LiteralPath (Join-Path $env:PG_PACKAGE 'pg10-2-release-manifest.json') -Raw|ConvertFrom-Json
$items=@($manifest.files|Where-Object {$_.install -ne 'none'})
foreach($item in $items){
 if($item.allow_absent -eq $true -and @($item.accepted_installed_filtered).Count -eq 0){continue}
 $path=target ([string]$item.install) ([string]$item.source_path)
 [IO.Directory]::CreateDirectory((Split-Path $path -Parent))|Out-Null
 $old=Join-Path $env:PG_OLD_TARGETS ([string]$item.source_path).Replace('/','\')
 [IO.File]::WriteAllBytes($path,[IO.File]::ReadAllBytes($old))
}
foreach($name in @('v20-shallow','v20-obv','v20-inside')){
 $switch=Join-Path $v20 ('robots\'+$name.Substring(4)+'\safety\stage8-trading-kill-switch.json')
 [IO.Directory]::CreateDirectory((Split-Path $switch -Parent))|Out-Null
 [IO.File]::WriteAllText($switch,'{"state":"HALTED"}',[Text.UTF8Encoding]::new($false))
}
[IO.Directory]::CreateDirectory((Join-Path $cc 'venv\Scripts'))|Out-Null
[IO.File]::WriteAllText((Join-Path $cc 'venv\Scripts\python.exe'),'synthetic-runtime',[Text.UTF8Encoding]::new($false))
$robots=@('v20-shallow','v20-obv','v20-inside')
function snapshot-history{
 $result=@{}
 $folders=@((Join-Path $cc 'data\private'),(Join-Path $cc 'data\control-audit'))
 foreach($name in $robots){
  $slug=$name.Substring(4)
  $folders+=(Join-Path $v20 ('robots\'+$slug+'\logs\archive'))
  foreach($path in @((Join-Path $v20 ('robots\'+$slug+'\state\v20-real-intents.sqlite3')),(Join-Path $v20 ('robots\'+$slug+'\safety\stage8-trading-kill-switch.json')))){
   $result[$path]=[IO.File]::ReadAllBytes($path)
  }
 }
 foreach($folder in $folders){
  if(Test-Path -LiteralPath $folder){foreach($file in @(Get-ChildItem -LiteralPath $folder -File -Recurse)){$result[$file.FullName]=[IO.File]::ReadAllBytes($file.FullName)}}
 }
 return $result
}
function assert-history-unchanged($snapshot){
 $current=snapshot-history
 need ($current.Count -eq $snapshot.Count) 'HISTORY_FILE_COUNT_CHANGED'
 foreach($path in $snapshot.Keys){
  need ($current.ContainsKey($path)) ('HISTORY_FILE_REMOVED_'+$path)
  need (([Convert]::ToBase64String($current[$path])) -ceq ([Convert]::ToBase64String($snapshot[$path]))) ('HISTORY_BYTES_CHANGED_'+$path)
 }
}
function snapshot-code{
 $result=@{}
 foreach($item in $items){
  $path=target ([string]$item.install) ([string]$item.source_path)
  $result[$path]=if(Test-Path -LiteralPath $path){[IO.File]::ReadAllBytes($path)}else{$null}
 }
 return $result
}
function assert-code-unchanged($snapshot){
 $current=snapshot-code
 need ($current.Count -eq $snapshot.Count) 'CODE_FILE_COUNT_CHANGED'
 foreach($path in $snapshot.Keys){
  need ($current.ContainsKey($path)) ('CODE_FILE_REMOVED_'+$path)
  if($null -eq $snapshot[$path]){need ($null -eq $current[$path]) ('CODE_FILE_CREATED_'+$path)}
  else{need (([Convert]::ToBase64String($current[$path])) -ceq ([Convert]::ToBase64String($snapshot[$path]))) ('CODE_BYTES_CHANGED_'+$path)}
 }
}
function snapshot-directory([string]$folder){
 $result=@{}
 if(Test-Path -LiteralPath $folder){foreach($file in @(Get-ChildItem -LiteralPath $folder -File -Recurse)){$result[$file.FullName]=[IO.File]::ReadAllBytes($file.FullName)}}
 return $result
}
function assert-directory-unchanged([string]$folder,$snapshot){
 $current=snapshot-directory $folder
 need ($current.Count -eq $snapshot.Count) 'BACKUP_FILE_COUNT_CHANGED'
 foreach($path in $snapshot.Keys){
  need ($current.ContainsKey($path)) ('BACKUP_FILE_REMOVED_'+$path)
  need (([Convert]::ToBase64String($current[$path])) -ceq ([Convert]::ToBase64String($snapshot[$path]))) ('BACKUP_BYTES_CHANGED_'+$path)
 }
}
function write-known-request([string]$id,[string]$decision){
 $path=Join-Path $cc ('data\private\cc07-requests\'+$id+'.jsonl')
 $rows=@(
  [ordered]@{schema='cc.v20.command-journal.v1';request_id=$id;utc='2026-12-01T00:00:00+00:00';phase='prepared';robot='v20-shallow';action='pause'},
  [ordered]@{schema='cc.v20.command-journal.v1';request_id=$id;utc='2026-12-01T00:00:01+00:00';phase='finished';decision=$decision}
 )
 $text=(@($rows|ForEach-Object {$_|ConvertTo-Json -Compress}) -join "`n")+"`n"
 [IO.File]::WriteAllText($path,$text,[Text.UTF8Encoding]::new($false))
}
function write-release-history([string]$id){
 $row=[ordered]@{schema='cc.v20.release.v1';approved=$true;robot='v20-shallow';action='pause';request_id=$id;actor_sid='S-1-5-18';issued_utc='2026-12-01T00:00:00+00:00';expires_utc='2026-12-01T00:01:30+00:00'}
 $path=Join-Path $cc ('data\private\cc07-release-history\'+$id+'.json')
 [IO.File]::WriteAllText($path,(($row|ConvertTo-Json -Compress)+"`n"),[Text.UTF8Encoding]::new($false))
}
function rotate-jsonl([string]$active,[string]$robot){
 $code="import runpy,sys;namespace=runpy.run_path(sys.argv[1]);namespace['rotate'](sys.argv[2],robot=(sys.argv[3] if len(sys.argv)>3 and sys.argv[3] else None))"
 try{
  $ErrorActionPreference='Continue'
  $output=@(& $script:pythonCC -I -B -c $code (Join-Path $panel 'deployment\v20_jsonl_history.py') $active $robot 2>&1)
  $exitCode=$LASTEXITCODE
 }finally{$ErrorActionPreference='Stop'}
 need ($exitCode -eq 0) ('FIXTURE_ROTATION_FAILED_'+($output -join '|'))
}
function append-compatible-history([string]$requestId,[string]$releaseId,[string]$decision){
 write-known-request $requestId $decision
 write-release-history $releaseId
 $audit=Join-Path $cc 'data\control-audit\v20-control.jsonl'
 $row=[ordered]@{schema='cc.v20.audit.v1';utc=[datetimeoffset]::UtcNow.ToString('o');request_id=$requestId;robot='v20-shallow';action='pause';actor_sid='S-1-5-18';phase='finished';result='verified_pause'}
 [IO.File]::AppendAllText($audit,(($row|ConvertTo-Json -Compress)+"`n"),[Text.UTF8Encoding]::new($false))
 rotate-jsonl $audit ''
 foreach($name in $robots){
  $active=Join-Path $v20 ('robots\'+$name.Substring(4)+'\logs\live-m15.jsonl')
  $row=[ordered]@{utc=[datetimeoffset]::UtcNow.ToString('o');robot=$name;state='HALTED_NO_NEW_ENTRIES'}
  [IO.File]::AppendAllText($active,(($row|ConvertTo-Json -Compress)+"`n"),[Text.UTF8Encoding]::new($false))
  rotate-jsonl $active $name
 }
}
function write-resolved-request([string]$id){
 $path=Join-Path $cc ('data\private\cc07-requests\'+$id+'.jsonl')
 $row=[ordered]@{schema='cc.v20.command-journal.v1';request_id=$id;utc=[datetimeoffset]::UtcNow.ToString('o');phase='resolved';robot='v20-shallow';action='pause';resolution='OPERATOR_TASK_SWITCH_AUDIT_AND_BROKER_RECONCILED_NO_RETRY'}
 [IO.File]::AppendAllText($path,(($row|ConvertTo-Json -Compress)+"`n"),[Text.UTF8Encoding]::new($false))
}
function assert-command-history-refused([string]$path){
 $snapshot=snapshot-history
 $transactionBefore=[IO.File]::ReadAllBytes((Join-Path $backup 'transaction.json'))
 $refused=$false
 try{& $env:PG_FULL_INSTALLER -mode recover -PackageRoot $env:PG_PACKAGE -BackupRoot $backup}catch{$refused=$_.Exception.Message -match 'PG10_2_ROLLBACK_NEW_RECOVERY_JOURNALS_FORWARD_RECOVERY_REQUIRED'}
 need $refused 'PENDING_UNKNOWN_OR_INVALID_COMMAND_HISTORY_ACCEPTED'
 assert-history-unchanged $snapshot
 need (([Convert]::ToBase64String([IO.File]::ReadAllBytes((Join-Path $backup 'transaction.json')))) -ceq ([Convert]::ToBase64String($transactionBefore))) 'REFUSAL_CHANGED_TRANSACTION'
 need ($script:listenerUp -and @($script:tasks.Values|Where-Object {$_ -ne 'Running'}).Count -eq 0) 'REFUSAL_STOPPED_RUNTIME'
 need ((identity-state) -ceq 'OLD') 'REFUSAL_CHANGED_CODE_STATE'
}
$durable=snapshot-history
$release=$manifest
$PackageRoot=$env:PG_PACKAGE
$manifestPath=Join-Path $PackageRoot 'pg10-2-release-manifest.json'
$pythonCC=$env:PG_PYTHON
$pythonBaseCC=Join-Path $cc 'runtime\python312\python.exe'
$ccMutex=$null
$ccMutexHeld=$false
$installerSource=Get-Content -LiteralPath $env:PG_FULL_INSTALLER -Raw -Encoding UTF8
$cut=[regex]::Match($installerSource,'(?m)^verify-package\r?$')
if(-not $cut.Success){throw 'FUNCTION_TOP_LEVEL_BOUNDARY_MISSING'}
$installerSource=$installerSource.Substring(0,$cut.Index)
$definitions=[regex]::Matches($installerSource,'(?ms)^function\s+.*?(?=^function\s+|\z)')
foreach($definition in $definitions){Invoke-Expression $definition.Value}
$releaseSha=sha256 ([IO.File]::ReadAllBytes((Join-Path $env:PG_PACKAGE 'pg10-2-release-manifest.json')))
$oldBytes=@{}
foreach($item in $items){
 if($item.allow_absent -eq $true -and @($item.accepted_installed_filtered).Count -eq 0){continue}
 $path=target ([string]$item.install) ([string]$item.source_path)
 $oldBytes[$path]=[IO.File]::ReadAllBytes($path)
}
$backup=Join-Path $root 'transaction'
$BackupRoot=$backup
& $env:PG_FULL_INSTALLER -mode check -PackageRoot $env:PG_PACKAGE
need ((identity-state) -ceq 'OLD') 'BASE12_NOT_OLD_BEFORE_INSTALL'
$refused=$false
try{verify-installed $true}catch{$refused=$_.Exception.Message -match 'PG10_2_NEW_IDENTITY_MISMATCH_'}
need $refused 'OLD_OR_SHARED_ACCEPTED_AS_CANONICAL_NEW'
& $env:PG_FULL_INSTALLER -mode install -PackageRoot $env:PG_PACKAGE -BackupRoot $backup
need ((identity-state) -ceq 'NEW') 'BASE13_NOT_NEW_AFTER_INSTALL'
verify-installed $true
$tx=Get-Content -LiteralPath (Join-Path $backup 'transaction.json') -Raw|ConvertFrom-Json
need ($tx.status -ceq 'COMPLETED' -and $tx.coherent_before -eq $true) 'COHERENT_INSTALL_NOT_COMPLETED'
$backupDoc=Get-Content -LiteralPath (Join-Path $backup 'backup.json') -Raw|ConvertFrom-Json
need ($backupDoc.coherent_before -eq $true) 'BASE12_BACKUP_NOT_COHERENT'
assert-history-unchanged $durable
append-compatible-history 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' 'eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee' 'REFUSED_PREFLIGHT'
$durable=snapshot-history
& $env:PG_FULL_INSTALLER -mode rollback -PackageRoot $env:PG_PACKAGE -BackupRoot $backup
need ((identity-state) -ceq 'OLD') 'BASE12_NOT_OLD_AFTER_ROLLBACK'
$rollbackTx=Get-Content -LiteralPath (Join-Path $backup 'transaction.json') -Raw|ConvertFrom-Json
need ($rollbackTx.status -ceq 'ROLLED_BACK') 'ROLLBACK_NOT_COMPLETED'
assert-history-unchanged $durable
append-compatible-history 'cccccccccccccccccccccccccccccccc' 'ffffffffffffffffffffffffffffffff' 'EXECUTED'
$durable=snapshot-history
& $env:PG_FULL_INSTALLER -mode recover -PackageRoot $env:PG_PACKAGE -BackupRoot $backup
need ((identity-state) -ceq 'OLD') 'BASE12_NOT_OLD_AFTER_RECOVER'
$recoverTx=Get-Content -LiteralPath (Join-Path $backup 'transaction.json') -Raw|ConvertFrom-Json
need ($recoverTx.status -ceq 'RECOVERED') 'RECOVER_NOT_COMPLETED'
assert-history-unchanged $durable
Write-Output 'PG10_2_BASE12_HISTORY_APPEND_PRESERVATION=PASS'
foreach($path in $oldBytes.Keys){
 need (([Convert]::ToBase64String([IO.File]::ReadAllBytes($path))) -ceq
       [Convert]::ToBase64String($oldBytes[$path])) ('BASE12_BYTES_NOT_RESTORED_'+$path)
}
need ($script:forbiddenCalls -eq 0) 'ARM_OR_HALT_OBSERVED'
Write-Output 'PG10_2_BASE12_OLD_NEW_ROLLBACK_RECOVER=PASS_COHERENT_SHARED_EXECUTION'
# Real PG10.2 files and history, with scheduler, broker and CC process calls simulated.
foreach($item in $items){
 $path=target ([string]$item.install) ([string]$item.source_path)
 $src=Join-Path $env:PG_PACKAGE ([string]$item.package_path).Replace('/','\')
 [IO.File]::WriteAllBytes($path,[IO.File]::ReadAllBytes($src))
}
$cc10=snapshot-code
foreach($item in @($items|Where-Object {$_.role -in @('CC_ADMIN','CC_CONTROLLER','CC_UI')})){
 $path=target ([string]$item.install) ([string]$item.source_path)
 [IO.File]::Copy((Join-Path $root ('base17\'+$item.source_path)),$path,$true)
}
$linkedPath=Join-Path $runtime 'r070_linked_sltp.py'
[IO.File]::Copy((Join-Path $root 'base17\V20_TradingSystem_M15\v20_runtime\r070_linked_sltp.py'),$linkedPath,$true)
$launcher16Path=Join-Path $stage 'v20-08-live-launch.ps1'
$live16Path=Join-Path $runtime 'finam_live.py'
$exec16Path=Join-Path $runtime 'finam_execution.py'
$exec16Item=@($manifest.files|Where-Object {$_.source_path -like '*/finam_execution.py'})[0]
[IO.File]::Copy((Join-Path $root 'launcher16.ps1'),$launcher16Path,$true)
[IO.File]::Copy((Join-Path $root 'finam_live.py'),$live16Path,$true)
[IO.File]::Copy((Join-Path $root 'finam_execution.py'),$exec16Path,$true)
need ((installed-identity $exec16Item $exec16Path) -ceq 'SHARED') 'BASE16_EXECUTION_NOT_SHARED'
need ((identity-state) -ceq 'OLD') 'BASE16_FALSE_MIXED'
[IO.File]::WriteAllBytes($exec16Path,$oldBytes[$exec16Path])
need ((identity-state) -ceq 'MIXED') 'BASE16_ACCEPTED_BASE12_EXECUTION'
[IO.File]::WriteAllBytes($exec16Path,$cc10[$exec16Path])
[IO.File]::WriteAllBytes($launcher16Path,$oldBytes[$launcher16Path])
[IO.File]::WriteAllBytes($live16Path,$oldBytes[$live16Path])
need ((identity-state) -ceq 'MIXED') 'BASE12_ACCEPTED_SHARED_EXECUTION'
[IO.File]::Copy((Join-Path $root 'launcher16.ps1'),$launcher16Path,$true)
[IO.File]::Copy((Join-Path $root 'finam_live.py'),$live16Path,$true)
foreach($version in @(16,17,18)){
 if($version -eq 17){
  foreach($item in $items){
   $path=target ([string]$item.install) ([string]$item.source_path)
   if($item.allow_absent -eq $true -and @($item.accepted_installed_filtered).Count -eq 0){
    if(Test-Path -LiteralPath $path){[IO.File]::Delete($path)}
    continue
   }
   [IO.File]::Copy((Join-Path $root ('base17\'+$item.source_path)),$path,$true)
  }
  need ((identity-state) -ceq 'OLD') 'BASE17_NOT_RECOGNIZED'
  $base17=snapshot-code
  foreach($path in $base17.Keys){
   if($null -eq $base17[$path]){continue}
   if([Convert]::ToBase64String($base17[$path]) -ceq [Convert]::ToBase64String($cc10[$path])){continue}
   [IO.File]::WriteAllBytes($path,$cc10[$path])
   need ((identity-state) -ceq 'MIXED') ('BASE17_ACCEPTED_MIXED_'+$path)
   [IO.File]::WriteAllBytes($path,$base17[$path])
  }
 }
 if($version -eq 18){
  foreach($path in $cc10.Keys){[IO.File]::WriteAllBytes($path,$cc10[$path])}
  verify-installed $true
 }
 $before=snapshot-code
 $point=Join-Path $root ('cc10-backup-'+$version)
 $calls=$script:brokerCalls
 & $env:PG_FULL_INSTALLER -mode check -PackageRoot $env:PG_PACKAGE
 need ($script:brokerCalls -eq $calls) 'CHECK_CALLED_BROKER'
 & $env:PG_FULL_INSTALLER -mode install -PackageRoot $env:PG_PACKAGE -BackupRoot $point
 need ($script:brokerCalls -gt $calls) 'COHERENT_FLAT_CHECK_SKIPPED'
 $receipt=Get-Content -LiteralPath (Join-Path $point 'transaction.json') -Raw|ConvertFrom-Json
 need ($receipt.coherent_before -eq $true -and $receipt.status -ceq 'COMPLETED') 'CC10_ROLLBACK_NOT_ELIGIBLE'
 assert-code-unchanged $cc10
 if($version -eq 17){
  $approval=Join-Path $cc 'data\private\cc07-requests\00000000000000000000000000000007.release.json'
  [IO.File]::WriteAllText($approval,'{}')
  $saved=snapshot-directory $point
  $blocked=$false
  try{& $env:PG_FULL_INSTALLER -mode rollback -PackageRoot $env:PG_PACKAGE -BackupRoot $point}catch{$blocked=$_.Exception.Message -match 'PG10_2_PENDING_CC_APPROVAL'}
  need $blocked 'CC10_PENDING_APPROVAL_IGNORED'
  assert-directory-unchanged $point $saved
  assert-code-unchanged $cc10
  [IO.File]::Delete($approval)
  $p3=Join-Path $cc 'data\private\cc07-release-history\00000000000000000000000000000007.json'
  $row=@{request_id='00000000000000000000000000000007';robot='v20-shallow';action='reset';p3_case=('f'*64);p3_verdict='CHECK_TERMINAL'}
  [IO.File]::WriteAllText($p3,($row|ConvertTo-Json -Compress))
  $blocked=$false
  try{& $env:PG_FULL_INSTALLER -mode rollback -PackageRoot $env:PG_PACKAGE -BackupRoot $point}catch{$blocked=$_.Exception.Message -match 'PG10_2_ROLLBACK_NEW_RECOVERY_JOURNALS_FORWARD_RECOVERY_REQUIRED'}
  need $blocked 'BASE17_ROLLBACK_AFTER_P3_RESET'
  assert-directory-unchanged $point $saved
  assert-code-unchanged $cc10
  [IO.File]::Delete($p3)
 }
 & $env:PG_FULL_INSTALLER -mode rollback -PackageRoot $env:PG_PACKAGE -BackupRoot $point
 assert-code-unchanged $before
 assert-history-unchanged $durable
 & $env:PG_FULL_INSTALLER -mode recover -PackageRoot $env:PG_PACKAGE -BackupRoot $point
 assert-code-unchanged $before
 assert-history-unchanged $durable
}
need ($script:forbiddenCalls -eq 0) 'CC10_UNEXPECTED_ARM_HALT'
foreach($path in $oldBytes.Keys){[IO.File]::WriteAllBytes($path,$oldBytes[$path])}
Write-Output 'PG10_2_BASE16_BASE17_CC10_RECOVERY=PASS'
$unknownId='00000000000000000000000000000001'
$unknownPath=Join-Path $cc ('data\private\cc07-requests\'+$unknownId+'.jsonl')
write-known-request $unknownId 'FAILED_UNKNOWN'
assert-command-history-refused $unknownPath
write-resolved-request $unknownId
assert-restore-compatible (backup-verify $backup)
$interruptedId='00000000000000000000000000000002'
$interruptedPath=Join-Path $cc ('data\private\cc07-requests\'+$interruptedId+'.jsonl')
$interrupted=[ordered]@{schema='cc.v20.command-journal.v1';request_id=$interruptedId;utc=[datetimeoffset]::UtcNow.ToString('o');phase='prepared';robot='v20-shallow';action='pause'}
[IO.File]::WriteAllText($interruptedPath,(($interrupted|ConvertTo-Json -Compress)+"`n"),[Text.UTF8Encoding]::new($false))
assert-command-history-refused $interruptedPath
write-resolved-request $interruptedId
assert-restore-compatible (backup-verify $backup)
$corruptId='00000000000000000000000000000003'
$corruptPath=Join-Path $cc ('data\private\cc07-requests\'+$corruptId+'.jsonl')
[IO.File]::WriteAllText($corruptPath,'{"schema":"incompatible"}'+"`n",[Text.UTF8Encoding]::new($false))
assert-command-history-refused $corruptPath
[IO.File]::Move($corruptPath,$corruptPath+'.rejected')
$invalidArchive=Join-Path $v20 'robots\shallow\logs\archive\live-m15-incompatible.jsonl'
[IO.File]::WriteAllText($invalidArchive,'incompatible-archive',[Text.UTF8Encoding]::new($false))
assert-command-history-refused $invalidArchive
Write-Output 'PG10_2_BASE12_PENDING_UNKNOWN_HISTORY_GUARDS=PASS'
$liveItem=@($manifest.files|Where-Object {$_.source_path -ceq 'V20_TradingSystem_M15/v20_runtime/finam_live.py'})[0]
$livePath=target 'v20_runtime' $liveItem.source_path
$launcherItem=@($manifest.files|Where-Object {$_.role -ceq 'LAUNCHER'})[0]
$launcherPath=target 'v20_stage' $launcherItem.source_path
$executionItem=@($manifest.files|Where-Object {$_.source_path -ceq 'V20_TradingSystem_M15/v20_runtime/finam_execution.py'})[0]
$executionPath=target 'v20_runtime' $executionItem.source_path
$newLive=Join-Path $env:PG_PACKAGE ([string]$liveItem.package_path).Replace('/','\')
$newLauncher=Join-Path $env:PG_PACKAGE ([string]$launcherItem.package_path).Replace('/','\')
[IO.File]::WriteAllBytes($livePath,[IO.File]::ReadAllBytes($newLive))
need ((identity-state) -ceq 'MIXED') 'OLD_LAUNCHER_NEW_LIVE_NOT_MIXED'
$mixedBackup=Join-Path $root 'mixed-backup'
backup-targets $mixedBackup $false
$mixedDoc=Get-Content -LiteralPath (Join-Path $mixedBackup 'backup.json') -Raw|ConvertFrom-Json
$mixedTx=[ordered]@{schema='pg10.2.install-transaction.v1';id='0123456789abcdef0123456789abcdef';release_sha256=$mixedDoc.release_sha256;backup_sha256=sha256 ([IO.File]::ReadAllBytes((Join-Path $mixedBackup 'backup.json')));status='COMPLETED';coherent_before=$false;cc_was_running=$true;last_write_id='';created_utc=[datetimeoffset]::UtcNow.ToString('o');updated_utc=[datetimeoffset]::UtcNow.ToString('o')}
write-json (Join-Path $mixedBackup 'transaction.json') $mixedTx $false
$refused=$false
try{& $env:PG_FULL_INSTALLER -mode recover -PackageRoot $env:PG_PACKAGE -BackupRoot $mixedBackup}catch{$refused=$_.Exception.Message -match 'PG10_2_RECOVERY_POINT_NOT_COHERENT_FORWARD_INSTALL_REQUIRED'}
need $refused 'MIXED_BACKUP_ACCEPTED_AS_COHERENT_RECOVERY_POINT'
[IO.File]::WriteAllBytes($livePath,$oldBytes[$livePath])
[IO.File]::WriteAllBytes($launcherPath,[IO.File]::ReadAllBytes($newLauncher))
need ((identity-state) -ceq 'MIXED') 'NEW_LAUNCHER_OLD_LIVE_NOT_MIXED'
[IO.File]::WriteAllBytes($launcherPath,$oldBytes[$launcherPath])
[IO.File]::AppendAllText($executionPath,'substantive-change',[Text.UTF8Encoding]::new($false))
need ((installed-identity $executionItem $executionPath) -ceq 'UNKNOWN') 'UNKNOWN_EXECUTION_BECAME_SHARED'
$refused=$false
try{verify-installed $false}catch{$refused=$_.Exception.Message -match 'PG10_2_UNKNOWN_INSTALLED_IDENTITY_'}
need $refused 'UNKNOWN_EXECUTION_ACCEPTED'
[IO.File]::WriteAllBytes($executionPath,$oldBytes[$executionPath])
need ((identity-state) -ceq 'OLD') 'BASE12_FINAL_OLD_NOT_RESTORED'
Write-Output 'PG10_2_BASE12_MIXED_UNKNOWN_GUARDS=PASS'
$historyDirectories=@(
 (Join-Path $cc 'data\private\cc07-requests'),
 (Join-Path $cc 'data\private\cc07-release-history'),
 (Join-Path $cc 'data\control-audit\archive'),
 (Join-Path $v20 'robots\shallow\logs\archive'),
 (Join-Path $v20 'robots\obv\logs\archive'),
 (Join-Path $v20 'robots\inside\logs\archive'))
function move-history-out([string]$label){
 foreach($source in $historyDirectories){
  if(Test-Path -LiteralPath $source){
   $destination=Join-Path $root ('history-quarantine\'+$label+'\'+$source.Substring($root.Length+1))
   [IO.Directory]::CreateDirectory((Split-Path $destination -Parent))|Out-Null
   [IO.Directory]::Move($source,$destination)
  }
 }
}
function move-history-back([string]$label){
 foreach($source in $historyDirectories){
  $saved=Join-Path $root ('history-quarantine\'+$label+'\'+$source.Substring($root.Length+1))
  if(Test-Path -LiteralPath $saved){
   if(Test-Path -LiteralPath $source){
    need (@(Get-ChildItem -LiteralPath $source).Count -eq 0) 'HISTORY_RETURN_DESTINATION_NOT_EMPTY'
    [IO.Directory]::Delete($source)
   }
   [IO.Directory]::CreateDirectory((Split-Path $source -Parent))|Out-Null
   [IO.Directory]::Move($saved,$source)
  }
 }
}
[IO.File]::Move($invalidArchive,$invalidArchive+'.rejected')
$raceCode=snapshot-code
$raceBackup=snapshot-directory $backup
$raceRestoreCalls=$script:restoreCalls
$env:PG_INJECT_PENDING='1'
$refused=$false
try{& $env:PG_FULL_INSTALLER -mode recover -PackageRoot $env:PG_PACKAGE -BackupRoot $backup}catch{$refused=$_.Exception.Message -match 'PG10_2_ROLLBACK_NEW_RECOVERY_JOURNALS_FORWARD_RECOVERY_REQUIRED'}
$env:PG_INJECT_PENDING='0'
need $refused 'FINAL_PENDING_RACE_NOT_BLOCKED'
assert-code-unchanged $raceCode
assert-directory-unchanged $backup $raceBackup
need ($script:restoreCalls -eq $raceRestoreCalls) 'FINAL_RACE_CALLED_RESTORE_TARGETS'
need ((-not $script:listenerUp) -and @($script:tasks.Values|Where-Object {$_ -ne 'Ready'}).Count -eq 0) 'FINAL_RACE_DID_NOT_LEAVE_QUIESCENT_STATE'
$injectedRequest=Join-Path $cc 'data\private\cc07-requests\00000000000000000000000000000004.jsonl'
$injectedRelease=Join-Path $cc 'data\private\cc07-v20-release.json'
[IO.File]::Move($injectedRequest,$injectedRequest+'.rejected')
[IO.File]::Move($injectedRelease,$injectedRelease+'.rejected')
& $env:PG_FULL_INSTALLER -mode recover -PackageRoot $env:PG_PACKAGE -BackupRoot $backup
Write-Output 'PG10_2_FINAL_RACE_PENDING_BLOCKED=PASS_NO_RESTORE_NO_TX_WRITE'
$historyItem=@($manifest.files|Where-Object {$_.role -ceq 'CC_HISTORY'})[0]
$historyPath=target ([string]$historyItem.install) ([string]$historyItem.source_path)
need (Test-Path -LiteralPath $historyPath) 'OPTIONAL_HISTORY_BASELINE_MISSING'
[IO.File]::Delete($historyPath)
$optionalBackup=Join-Path $root 'optional-history-backup'
& $env:PG_FULL_INSTALLER -mode install -PackageRoot $env:PG_PACKAGE -BackupRoot $optionalBackup
need ((identity-state) -ceq 'NEW') 'OPTIONAL_HISTORY_NEW_INSTALL_FAILED'
$optionalCode=snapshot-code
$optionalBackupBytes=snapshot-directory $optionalBackup
$optionalRestoreCalls=$script:restoreCalls
$refused=$false
try{& $env:PG_FULL_INSTALLER -mode rollback -PackageRoot $env:PG_PACKAGE -BackupRoot $optionalBackup}catch{$refused=$_.Exception.Message -match 'PG10_2_RESTORE_HISTORY_IDENTITY_UNPROVEN_FORWARD_RECOVERY_REQUIRED'}
need $refused 'OPTIONAL_HISTORY_ABSENT_WITH_ARCHIVES_ACCEPTED'
assert-code-unchanged $optionalCode
assert-directory-unchanged $optionalBackup $optionalBackupBytes
need ($script:restoreCalls -eq $optionalRestoreCalls) 'OPTIONAL_HISTORY_ARCHIVE_FAILURE_CALLED_RESTORE'
need ((identity-state) -ceq 'NEW') 'OPTIONAL_HISTORY_ARCHIVE_FAILURE_CHANGED_CODE'
move-history-out 'optional'
& $env:PG_FULL_INSTALLER -mode rollback -PackageRoot $env:PG_PACKAGE -BackupRoot $optionalBackup
need (-not (Test-Path -LiteralPath $historyPath)) 'OPTIONAL_HISTORY_NEW_FILE_NOT_REMOVED'
need ((identity-state) -ceq 'OLD') 'OPTIONAL_HISTORY_ROLLBACK_NOT_OLD'
& $env:PG_FULL_INSTALLER -mode recover -PackageRoot $env:PG_PACKAGE -BackupRoot $optionalBackup
need (-not (Test-Path -LiteralPath $historyPath)) 'OPTIONAL_HISTORY_RECOVER_RECREATED_OLD_ABSENT_FILE'
need ((identity-state) -ceq 'OLD') 'OPTIONAL_HISTORY_RECOVER_NOT_OLD'
verify-installed $false
Write-Output 'PG10_2_OPTIONAL_HISTORY_ABSENT_ROLLBACK_RECOVER=PASS'
Write-Output 'PG10_2_OPTIONAL_HISTORY_ARCHIVE_MATRIX=PASS'
[IO.File]::WriteAllBytes($historyPath,[IO.File]::ReadAllBytes((Join-Path $env:PG_OLD_TARGETS ([string]$historyItem.source_path).Replace('/','\'))))
move-history-back 'optional'
function run-historical-identity([string]$role,[string]$identity,[string]$label){
 foreach($baselineRole in @('CC_ADMIN','CC_EXPORTER')){
  $baselineItem=@($manifest.files|Where-Object {$_.role -ceq $baselineRole})[0]
  $baselinePath=target ([string]$baselineItem.install) ([string]$baselineItem.source_path)
  $baselineBytes=Join-Path $env:PG_OLD_TARGETS ([string]$baselineItem.source_path).Replace('/','\')
  [IO.File]::WriteAllBytes($baselinePath,[IO.File]::ReadAllBytes($baselineBytes))
 }
 $item=@($manifest.files|Where-Object {$_.role -ceq $role})[0]
 $path=target ([string]$item.install) ([string]$item.source_path)
 $historical=Join-Path $env:PG_HISTORICAL_TARGETS ([string]$item.source_path).Replace('/','\')
 [IO.File]::WriteAllBytes($path,[IO.File]::ReadAllBytes($historical))
 need ((raw-blob $path) -ceq $identity) ('HISTORICAL_FIXTURE_IDENTITY_'+$label)
 $historicalBackup=Join-Path $root ('historical-'+$label+'-backup')
 & $env:PG_FULL_INSTALLER -mode install -PackageRoot $env:PG_PACKAGE -BackupRoot $historicalBackup
 need ((identity-state) -ceq 'NEW') ('HISTORICAL_NEW_INSTALL_FAILED_'+$label)
 $code=snapshot-code
 $backupBytes=snapshot-directory $historicalBackup
 $restoreCalls=$script:restoreCalls
 $refused=$false
 try{& $env:PG_FULL_INSTALLER -mode rollback -PackageRoot $env:PG_PACKAGE -BackupRoot $historicalBackup}catch{$refused=$_.Exception.Message -match 'PG10_2_RESTORE_HISTORY_IDENTITY_UNPROVEN_FORWARD_RECOVERY_REQUIRED'}
 need $refused ('HISTORICAL_IDENTITY_WITH_HISTORY_ACCEPTED_'+$label)
 assert-code-unchanged $code
 assert-directory-unchanged $historicalBackup $backupBytes
 need ($script:restoreCalls -eq $restoreCalls) ('HISTORICAL_FAILURE_CALLED_RESTORE_'+$label)
 need ((identity-state) -ceq 'NEW') ('HISTORICAL_FAILURE_CHANGED_CODE_'+$label)
 move-history-out $label
 & $env:PG_FULL_INSTALLER -mode rollback -PackageRoot $env:PG_PACKAGE -BackupRoot $historicalBackup
 need ((raw-blob $path) -ceq $identity) ('HISTORICAL_LEGACY_ROLLBACK_IDENTITY_'+$label)
 need ((identity-state) -ceq 'OLD') ('HISTORICAL_LEGACY_ROLLBACK_NOT_OLD_'+$label)
 & $env:PG_FULL_INSTALLER -mode recover -PackageRoot $env:PG_PACKAGE -BackupRoot $historicalBackup
 need ((raw-blob $path) -ceq $identity) ('HISTORICAL_LEGACY_RECOVER_IDENTITY_'+$label)
 need ((identity-state) -ceq 'OLD') ('HISTORICAL_LEGACY_RECOVER_NOT_OLD_'+$label)
 move-history-back $label
 Write-Output ('PG10_2_HISTORICAL_'+$label+'_IDENTITY_MATRIX=PASS')
}
run-historical-identity 'CC_ADMIN' 'ef2fa2cd6b0ddfefc920548995274f123c5884bf' 'ADMIN'
run-historical-identity 'CC_EXPORTER' '969d9cef2832b5b8ec243ef275de5e63c4e820a2' 'EXPORTER'
foreach($item in $items){
 $path=target ([string]$item.install) ([string]$item.source_path)
 if($item.allow_absent -eq $true -and @($item.accepted_installed_filtered).Count -eq 0){
  if(Test-Path -LiteralPath $path){[IO.File]::Delete($path)}
  continue
 }
 $current=Join-Path $env:PG_CURRENT_TARGETS ([string]$item.source_path).Replace('/','\')
 [IO.File]::WriteAllBytes($path,[IO.File]::ReadAllBytes($current))
}
need ((identity-state) -ceq 'OLD') 'CURRENT_PG10_8_NOT_RECOGNIZED'
$currentCode=snapshot-code
$currentBackup=Join-Path $root 'current-pg10-8-backup'
& $env:PG_FULL_INSTALLER -mode install -PackageRoot $env:PG_PACKAGE -BackupRoot $currentBackup
need ((identity-state) -ceq 'NEW') 'CURRENT_PG10_8_NEW_INSTALL_FAILED'
& $env:PG_FULL_INSTALLER -mode rollback -PackageRoot $env:PG_PACKAGE -BackupRoot $currentBackup
assert-code-unchanged $currentCode
need ((identity-state) -ceq 'OLD') 'CURRENT_PG10_8_ROLLBACK_NOT_OLD'
& $env:PG_FULL_INSTALLER -mode recover -PackageRoot $env:PG_PACKAGE -BackupRoot $currentBackup
assert-code-unchanged $currentCode
need ((identity-state) -ceq 'OLD') 'CURRENT_PG10_8_RECOVER_NOT_OLD'
Write-Output 'PG10_2_CURRENT_PG10_8_INSTALL_ROLLBACK_RECOVER=PASS_EXACT'
'''
            script = root / "base12-shared.ps1"
            harness = harness.replace("$script:", "$global:")
            script.write_text(harness, encoding="utf-8-sig")
            environment = os.environ.copy()
            environment.update(PG_ROOT=str(root), PG_PACKAGE=str(package),
                               PG_FULL_INSTALLER=str(installer),
                               PG_OLD_TARGETS=str(old_targets), PG_SYNTHETIC_ADMIN="1",
                               PG_PYTHON=sys.executable,
                               PG_HISTORICAL_TARGETS=str(historical_targets),
                               PG_CURRENT_TARGETS=str(current_targets))
            result = subprocess.run(
                ["powershell.exe", "-noprofile", "-noninteractive",
                 "-executionpolicy", "bypass", "-file", str(script)],
                cwd=root, env=environment, capture_output=True, text=True,
                timeout=270, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("PG10_2_BASE12_OLD_NEW_ROLLBACK_RECOVER=PASS_COHERENT_SHARED_EXECUTION", result.stdout)
            self.assertIn("PG10_2_BASE12_HISTORY_APPEND_PRESERVATION=PASS", result.stdout)
            self.assertIn("PG10_2_BASE16_BASE17_CC10_RECOVERY=PASS", result.stdout)
            self.assertIn("PG10_2_BASE12_PENDING_UNKNOWN_HISTORY_GUARDS=PASS", result.stdout)
            self.assertIn("PG10_2_BASE12_MIXED_UNKNOWN_GUARDS=PASS", result.stdout)
            self.assertIn("PG10_2_OPTIONAL_HISTORY_ABSENT_ROLLBACK_RECOVER=PASS", result.stdout)
            self.assertIn("PG10_2_OPTIONAL_HISTORY_ARCHIVE_MATRIX=PASS", result.stdout)
            self.assertIn("PG10_2_FINAL_RACE_PENDING_BLOCKED=PASS_NO_RESTORE_NO_TX_WRITE", result.stdout)
            self.assertIn("PG10_2_HISTORICAL_ADMIN_IDENTITY_MATRIX=PASS", result.stdout)
            self.assertIn("PG10_2_HISTORICAL_EXPORTER_IDENTITY_MATRIX=PASS", result.stdout)
            self.assertIn("PG10_2_CURRENT_PG10_8_INSTALL_ROLLBACK_RECOVER=PASS_EXACT", result.stdout)

    def test_windows_real_git_lf_crlf_installed_identity_and_exact_restore(self):
        if os.name != "nt":
            self.skipTest("native Windows real Git installer identity scenario")
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        live = "V20_TradingSystem_M15/v20_runtime/finam_live.py"
        execution = "V20_TradingSystem_M15/v20_runtime/finam_execution.py"
        with tempfile.TemporaryDirectory(prefix="pg10-2-real-git-identity-") as temporary:
            root = Path(temporary)
            package = root / "staging/package"
            derived = materialize_package(manifest, package, root / "build")
            old = historical_installed_bytes(manifest, root / "old-build")
            old[live] = old[live].replace(b"\n", b"\r\n")
            for row in manifest["files"]:
                if row["source_path"] not in old:
                    continue
                path = installed_target(root, row)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(old[row["source_path"]])
            expected = {
                "old-live-lf": (old[live].replace(b"\r\n", b"\n"),
                                "5d30270d3936fb52f58a61aa3abbf070d7df6b57"),
                "old-live-crlf": (old[live],
                                  "1eeb71cfaf81a56e65062a375ed9362fd805512a"),
                "old-execution-lf": (old[execution],
                                     "0fc4c454d55f37e4e87fd74e3370cbc1ad83b53f"),
                "old-execution-crlf": (old[execution].replace(b"\n", b"\r\n"),
                                       "36fc779e3a41e3cbe992d88de9802b2b237e17e6"),
                "new-live": (derived[live],
                             "d922ed590c0e018d1d4e3f6ac8c1d5ef6c62bcfa"),
                "new-execution": (derived[execution],
                                  "6e6443369f90686d98ebedb8d36d49022e0f100c"),
            }
            hashes = root / "real-git-hashes"
            hashes.mkdir()
            for name, (data, identity) in expected.items():
                path = hashes / name
                path.write_bytes(data)
                self.assertEqual(raw_git_blob(path, root), identity, name)
            outside = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"],
                                     cwd=root, capture_output=True, text=True, check=False)
            self.assertNotEqual(outside.returncode, 0, outside.stdout + outside.stderr)
            installer_text = (RELEASE / "pg10-2-all3-cc-install.ps1").read_text(encoding="utf-8")
            installer_text = installer_text.replace("C:\\V20Lab", "@V20@").replace("C:\\Control Center", "@CC@")
            installer_text = installer_text.replace("@V20@", str(root / "V20Lab")).replace("@CC@", str(root / "Control Center"))
            installer = root / "staging/pg10-2-all3-cc-install.ps1"
            installer.write_text(installer_text, encoding="utf-8-sig")
            harness = r'''
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$source=Get-Content -LiteralPath $env:PG_INSTALLER -Raw -Encoding UTF8
$cut=[regex]::Match($source,'(?m)^verify-package\r?$')
if(-not $cut.Success){throw 'FUNCTION_TOP_LEVEL_BOUNDARY_MISSING'}
$source=$source.Substring(0,$cut.Index)
$v20=Join-Path $env:PG_ROOT 'V20Lab'
$cc=Join-Path $env:PG_ROOT 'Control Center'
$panel=Join-Path $cc 'v20-preview-d80f2446'
$stage=Join-Path $v20 'pretrade-08\live-08'
$runtime=Join-Path $v20 'pretrade-08\live-runtime-08\V20_TradingSystem_M15\v20_runtime'
$pythonCC=Join-Path $cc 'venv\Scripts\python.exe'
$pythonBaseCC=Join-Path $cc 'runtime\python312\python.exe'
$robots=@('v20-shallow','v20-obv','v20-inside')
$PackageRoot=$env:PG_PACKAGE
$BackupRoot=Join-Path $env:PG_ROOT 'backup'
$manifestPath=Join-Path $PackageRoot 'pg10-2-release-manifest.json'
$release=Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8|ConvertFrom-Json
$releaseSha=$null
$ccMutex=$null
$ccMutexHeld=$false
$definitions=[regex]::Matches($source,'(?ms)^function\s+.*?(?=^function\s+|\z)')
foreach($definition in $definitions){Invoke-Expression $definition.Value}
$releaseSha=sha256 ([IO.File]::ReadAllBytes($manifestPath))
$items=@($release.files|Where-Object {$_.install -ne 'none'})
$liveItem=@($release.files|Where-Object {$_.source_path -ceq 'V20_TradingSystem_M15/v20_runtime/finam_live.py'})[0]
$livePath=target 'v20_runtime' $liveItem.source_path
verify-installed $false
need ((identity-state) -ceq 'OLD') 'OLD_CRLF_LF_NOT_RECOGNIZED'
$refused=$false
try{verify-installed $true}catch{$refused=$_.Exception.Message -match 'PG10_2_NEW_IDENTITY_MISMATCH_'}
need $refused 'OLD_ACCEPTED_AS_CANONICAL_NEW'
$oldBytes=@{}
foreach($item in $items){
 $path=target ([string]$item.install) ([string]$item.source_path)
 if(Test-Path -LiteralPath $path){$oldBytes[$path]=[IO.File]::ReadAllBytes($path)}
}
backup-targets $BackupRoot $true
$backup=backup-verify $BackupRoot
foreach($item in $items){
 $path=target ([string]$item.install) ([string]$item.source_path)
 [IO.Directory]::CreateDirectory((Split-Path $path -Parent))|Out-Null
 $new=Join-Path $PackageRoot ([string]$item.package_path).Replace('/','\')
 [IO.File]::WriteAllBytes($path,[IO.File]::ReadAllBytes($new))
}
verify-installed $true
need ((identity-state) -ceq 'NEW') 'CANONICAL_NEW_NOT_RECOGNIZED'
assert-targets-known $backup
restore-targets $BackupRoot $backup
verify-backup-installed $backup
foreach($path in $oldBytes.Keys){
 need (([Convert]::ToBase64String([IO.File]::ReadAllBytes($path))) -ceq
       [Convert]::ToBase64String($oldBytes[$path])) ('ORIGINAL_BYTES_CHANGED_'+$path)
}
foreach($item in @($items|Where-Object {$_.allow_absent -eq $true})){
 $path=target ([string]$item.install) ([string]$item.source_path)
 need (-not (Test-Path -LiteralPath $path)) 'ABSENT_OLD_FILE_NOT_REMOVED_BY_SHARED_RESTORE'
}
need ((identity-state) -ceq 'OLD') 'SHARED_ROLLBACK_RECOVERY_RESTORE_NOT_OLD'
Write-Output 'PG10_2_REAL_GIT_BACKUP_RECOVERY_ROLLBACK=PASS_EXACT_CRLF_LF_BYTES'
$newLive=Join-Path $PackageRoot ([string]$liveItem.package_path).Replace('/','\')
[IO.File]::WriteAllBytes($livePath,[IO.File]::ReadAllBytes($newLive))
need ((identity-state) -ceq 'MIXED') 'MIXED_STATE_NOT_RECOGNIZED'
verify-installed $false
[IO.File]::AppendAllText($livePath,'substantive-content-change',[Text.UTF8Encoding]::new($false))
need ((installed-identity $liveItem $livePath) -ceq 'UNKNOWN') 'SUBSTANTIVE_CHANGE_NOT_UNKNOWN'
$refused=$false
try{verify-installed $false}catch{$refused=$_.Exception.Message -match 'PG10_2_UNKNOWN_INSTALLED_IDENTITY_'}
need $refused 'SUBSTANTIVE_CHANGE_ACCEPTED_BY_VERIFY_INSTALLED'
$refused=$false
try{assert-targets-known $backup}catch{$refused=$_.Exception.Message -match 'PG10_2_UNKNOWN_TARGET_BYTES_'}
need $refused 'SUBSTANTIVE_CHANGE_ACCEPTED_BY_RECOVERY_ROLLBACK'
Write-Output 'PG10_2_REAL_GIT_OLD_NEW_MIXED_UNKNOWN=PASS'
[IO.File]::WriteAllBytes($livePath,$oldBytes[$livePath])
need ((identity-state) -ceq 'OLD') 'OLD_RESTORE_AFTER_NEGATIVE_WITNESS_FAILED'
foreach($name in $robots){
 $switch=Join-Path $v20 ('robots\'+$name.Substring(4)+'\safety\stage8-trading-kill-switch.json')
 [IO.Directory]::CreateDirectory((Split-Path $switch -Parent))|Out-Null
 [IO.File]::WriteAllText($switch,'{"state":"HALTED"}',[Text.UTF8Encoding]::new($false))
}
function Get-ScheduledTask{param($TaskName,$TaskPath,$ErrorAction);return [pscustomobject]@{State='Running'}}
$check=@(& $env:PG_INSTALLER -mode check -PackageRoot $PackageRoot) -join '|'
need ($check -match 'PG10_2_CHECK=PASS_PACKAGE_AND_KNOWN_OLD_OR_NEW_INSTALLED_BYTES_ONLY') ('REAL_CHECK_FAILED_'+$check)
need ($check -match 'PG10_2_LIVE_BROKER_PROTECTION=NOT_CHECKED') 'REAL_CHECK_BROKER_BOUNDARY_MISSING'
Write-Output 'PG10_2_REAL_GIT_CHECK_OUTSIDE_GIT_CHECKOUT=PASS_NO_FINAM'
'''
            script = root / "real-git-identity.ps1"
            script.write_text(harness, encoding="utf-8-sig")
            environment = os.environ.copy()
            environment.update(PG_ROOT=str(root), PG_PACKAGE=str(package),
                               PG_INSTALLER=str(installer))
            result = subprocess.run(
                ["powershell.exe", "-noprofile", "-noninteractive",
                 "-executionpolicy", "bypass", "-file", str(script)],
                cwd=root, env=environment, capture_output=True, text=True,
                timeout=60, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            for marker in ("PG10_2_REAL_GIT_BACKUP_RECOVERY_ROLLBACK=PASS",
                           "PG10_2_REAL_GIT_OLD_NEW_MIXED_UNKNOWN=PASS",
                           "PG10_2_REAL_GIT_CHECK_OUTSIDE_GIT_CHECKOUT=PASS"):
                self.assertIn(marker, result.stdout)

    def test_new_powershell_files_parse_without_execution(self):
        if os.name != "nt":
            self.skipTest("native Windows PowerShell parser")
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        build_derived(manifest, workspace.name)
        for path in (Path(workspace.name) / RELEASE.relative_to(ROOT) / "pg10-2-v20-08-live-launch.ps1",
                     RELEASE / "pg10-2-all3-cc-install.ps1"):
            literal = str(path).replace("'", "''")
            command = ("$e=$null;$t=$null;[void][System.Management.Automation.Language.Parser]::"
                       "ParseFile('" + literal + "',[ref]$t,[ref]$e);"
                       "if($e.Count){$e|Out-String|Write-Output;exit 1}")
            result = subprocess.run(
                ["powershell.exe", "-noprofile", "-noninteractive", "-command", command],
                capture_output=True, text=True, timeout=20, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
